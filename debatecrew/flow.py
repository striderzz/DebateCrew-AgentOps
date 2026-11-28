"""The debate as a CrewAI Flow.

    research -> debate_rounds -> judge -> bias_checks -> finish

Four CrewAI agents: Researcher, Proponent, Opponent, Judge. The position-swap
check and the optional panel are extra runs of the Judge, not extra agents.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from crewai import Agent  # noqa: E402
from crewai.flow.flow import Flow, listen, start  # noqa: E402

from . import bias, prompts, research  # noqa: E402
from . import config as _config  # noqa: F401  (sets CrewAI telemetry env vars before import)
from .config import RoleModel, Settings  # noqa: E402
from .llm.crew_llm import CrewLLM  # noqa: E402
from .llm.registry import build_provider  # noqa: E402
from .schemas import BiasReport, DebateConfig, DebateState, JudgeVerdict, Source, Turn, round_name  # noqa: E402

EventSink = Callable[[str, dict[str, Any]], None]

ROLE_SETTINGS = {
    # role: (max_tokens, effort)
    "researcher": (8000, "low"),
    "debater": (4096, None),
    "judge": (16000, "high"),
    "panel_judge": (16000, None),
}


class DebateFlow(Flow[DebateState]):
    def __init__(
        self,
        debate_id: str,
        cfg: DebateConfig,
        settings: Settings,
        emit: EventSink | None = None,
        uploaded_docs: list[tuple[str, str]] | None = None,
        **kwargs: Any,
    ):
        super().__init__(**kwargs)
        self.state.id = debate_id
        self.state.config = cfg
        self.settings = settings
        self._emit = emit or (lambda _t, _p: None)
        self._docs = uploaded_docs or []

    # ---- helpers -------------------------------------------------------
    def _llm(self, role: str, tag: str, rm: RoleModel | None = None, web_search: int = 0) -> CrewLLM:
        rm = rm or self.settings.models[role]
        max_tokens, effort = ROLE_SETTINGS[role]
        return CrewLLM(
            build_provider(rm, self.settings),
            model=rm.model,
            role_tag=tag,
            debate_id=self.state.id,
            max_tokens=max_tokens,
            effort=effort if rm.provider == "anthropic" else None,
            web_search_max_uses=web_search,
            budget_usd=self.settings.monthly_budget_usd,
        )

    @staticmethod
    def _agent(spec: dict[str, str], llm: CrewLLM) -> Agent:
        return Agent(role=spec["role"], goal=spec["goal"], backstory=spec["backstory"], llm=llm,
                     allow_delegation=False, max_iter=2, verbose=False)

    def _status(self, step: str, message: str) -> None:
        self._emit("status", {"step": step, "message": message})

    # ---- steps ---------------------------------------------------------
    @start()
    async def gather_evidence(self) -> None:
        cfg = self.state.config
        assert cfg is not None
        self.state.status = "running"
        sources: list[Source] = []
        if cfg.research == "web":
            self._status("research", "Researcher is searching the web")
            llm = self._llm("researcher", "research", web_search=3)
            agent = self._agent(prompts.RESEARCHER, llm)
            await agent.kickoff_async(prompts.research_task(cfg.motion, cfg.context))
            cites = [c for r in llm.results for c in r.citations]
            origin = "fake" if self.settings.models["researcher"].provider == "fake" else "web"
            sources = research.sources_from_citations(cites, origin=origin)
        elif cfg.research == "uploads":
            self._status("research", "Researcher is ranking passages from your documents")
            sources = research.sources_from_documents(cfg.motion, self._docs)
        self.state.sources = sources
        self._emit("sources", {"sources": [s.model_dump() for s in sources]})

    @listen(gather_evidence)
    async def debate_rounds(self) -> None:
        cfg = self.state.config
        assert cfg is not None
        agents = {}
        for side in ("pro", "con"):
            llm = self._llm("debater", f"debater:{side}")
            agents[side] = (self._agent(prompts.DEBATER[side], llm), llm)
        for rnd in range(1, cfg.rounds + 1):
            label = round_name(rnd, cfg.rounds)
            for side in ("pro", "con"):
                agent, llm = agents[side]
                llm.role_tag = f"debater:{side}:{label}"
                self._emit("turn_started", {"round": rnd, "round_name": label, "side": side})
                task = prompts.debater_task(side, cfg.motion, cfg.context, self.state.sources,
                                            self.state.turns, rnd, label)
                out = await agent.kickoff_async(task)
                text = out.raw.strip()
                turn = Turn(id=f"r{rnd}-{side}", round=rnd, round_name=label, side=side, text=text,
                            cited=research.cited_ids(text))
                self.state.turns.append(turn)
                self._emit("turn", {"turn": turn.model_dump()})

    async def _judge_once(self, order: str, role: str, tag: str) -> Any:
        cfg = self.state.config
        assert cfg is not None
        labels, _ = bias.ordering(order)
        turns = bias.ordered_turns(self.state.turns, order)
        rm = self.settings.models[role]
        llm = self._llm(role, tag)
        agent = self._agent(prompts.JUDGE, llm)
        out = await agent.kickoff_async(
            prompts.judge_task(cfg.motion, cfg.context, self.state.sources, turns, labels),
            response_format=JudgeVerdict,
        )
        verdict = out.pydantic if isinstance(out.pydantic, JudgeVerdict) else JudgeVerdict.model_validate_json(out.raw)
        return bias.resolve(verdict, order, rm.model)

    @listen(debate_rounds)
    async def judge(self) -> None:
        self._status("judge", "Judge is fact-checking and scoring")
        self.state.verdict = await self._judge_once("pro_first", "judge", "judge")
        self._emit("verdict", {"verdict": self.state.verdict.model_dump()})

    @listen(judge)
    async def bias_checks(self) -> None:
        cfg = self.state.config
        assert cfg is not None and self.state.verdict is not None
        report = BiasReport()
        jobs = []
        if cfg.position_swap:
            jobs.append(("swap", self._judge_once("con_first", "judge", "judge:swap")))
        if cfg.judge_panel:
            jobs.append(("panel", self._judge_once("pro_first", "panel_judge", "panel")))
        if jobs:
            self._status("bias", "Re-judging with the order flipped" if cfg.position_swap else "Asking the panel")
            results = await asyncio.gather(*(j for _, j in jobs), return_exceptions=True)
            for (kind, _), res in zip(jobs, results, strict=True):
                if isinstance(res, Exception):
                    self._emit("warning", {"message": f"{kind} judge failed: {res}"})
                    continue
                if kind == "swap":
                    report.swap_winner = res.winner
                    report.swap_consistent = res.winner == self.state.verdict.winner
                else:
                    report.panel.append(res)
            report.panel_agreement = bias.agreement(self.state.verdict, report.panel)
        self.state.bias = report
        self._emit("bias", {"bias": report.model_dump()})

    async def rejudge(self, rm: RoleModel, tag: str) -> tuple[Any, Any]:
        """Judge the finished transcript with another model, in both orders (used by the eval ablation)."""
        self.settings = self.settings.model_copy(update={"models": {**self.settings.models, "judge_compare": rm}})
        ROLE_SETTINGS.setdefault("judge_compare", ROLE_SETTINGS["judge"])
        return await asyncio.gather(
            self._judge_once("pro_first", "judge_compare", tag),
            self._judge_once("con_first", "judge_compare", f"{tag}:swap"),
        )

    @listen(bias_checks)
    def finish(self) -> None:
        from .memo import render_memo

        self.state.memo = render_memo(self.state)
        self.state.status = "done"
