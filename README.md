# DebateCrew AgentOps

A multi-agent stress-test for decisions. Give it a motion such as "we should use Postgres rather than MongoDB". Two Claude agents argue it over several rounds with cited evidence, a third agent fact-checks every claim and scores both sides, and you get a decision memo. Built on CrewAI, FastAPI and Next.js.

## The problem

Asking one model "should we do X?" gets one confident answer, shaped by how the question was phrased. You do not see the strongest case against it, which claims have a source, or whether the model would say the same if the arguments arrived in another order.

DebateCrew makes each of those visible:

- Both sides are argued by an agent assigned to that side
- Factual claims cite a numbered evidence pack, and the judge marks each one supported, unsupported or uncited
- The judge scores the transcript again with names hidden and the speaking order flipped, and a changed winner is flagged
- An eval harness measures the judge on motions with a known correct side

## Features

- **Debate**: opening, rebuttal and closing rounds (2 to 5), streamed turn by turn
- **Evidence**: Claude web search, or your own PDF, Markdown and text files, with a source drawer behind every citation
- **Judge**: structured verdict (argument, evidence, rebuttal, fallacies, confidence, rationale) and a decision memo with risks and what would change the call
- **Bias controls**: position swap, and an optional second judge from another model family with agreement reporting
- **Cost control**: per-agent token and cost ledger, estimate before you start, monthly budget cap
- **Providers**: Anthropic by default, OpenAI, or any OpenAI-compatible endpoint; keys are added and tested in the Settings page while the app runs
- **History**: every event is stored, so any debate can be replayed; memos export to Markdown
- **Public showcase**: a read-only build that replays recorded debates, with no backend and no keys

## Architecture

```mermaid
flowchart LR
    U[Next.js dashboard] -- REST --> A[FastAPI]
    A -- SSE event stream --> U
    A --> F[CrewAI Flow]
    subgraph Crew
      R[Researcher] --> D[Proponent and Opponent]
      D --> J[Judge]
      J --> S[Position swap and panel]
    end
    F --> Crew
    Crew --> L[CrewLLM adapter]
    L --> P[Claude, OpenAI or compatible API]
    L --> C[(Cost ledger)]
    F --> DB[(SQLite: debates and events)]
    DB --> A
    DB -- export --> X[Static showcase on Vercel]
```

## How it works

1. **Research.** The Researcher runs up to 3 web searches. Its citations become sources `S1` to `S8`, each with URL, title and quoted snippet. With your own files, passages are ranked by term overlap with the motion instead.
2. **Debate.** The Proponent and Opponent take turns. Each sees the evidence pack and the transcript so far, and may only cite ids from the pack.
3. **Judge.** The judge sees "Debater A" and "Debater B", never "Proponent" or "Opponent". One structured call returns the fact-check, the scores, the verdict and the memo fields.
4. **Bias check.** The same judge scores again with A and B swapped and the new A speaking first. The optional panel judge scores the original order.
5. **Memo.** Code renders the memo from the structured verdict, so no extra model call can change the conclusion.

Four CrewAI agents do the work. The swap and panel checks are extra judge runs, not extra agents.

## Default models

| Role | Model | Why |
|---|---|---|
| Researcher | `claude-sonnet-5-5` | Needs web search and source judgment |
| Debaters | `claude-haiku-5-5` | Most calls, so the cheapest tier |
| Judge | `claude-fable-5-2` | Decides the result, so the strongest tier |
| Panel judge (optional) | `gpt-5-mini` | A different model family |

All four can be changed in Settings.

## Tech stack

| Layer | Choice |
|---|---|
| Agents and orchestration | CrewAI 1.15 (Flow and Agents, custom `BaseLLM`) |
| Models | `anthropic` and `openai` official SDKs |
| Structured output | Pydantic models turned into strict JSON schemas |
| API | FastAPI, server-sent events |
| Storage | SQLite with SQLModel |
| Dashboard | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Delivery | Docker Compose, GitHub Actions, Vercel (showcase) |
| Quality | pytest with a deterministic fake LLM, ruff, eslint |

## Project structure

```
debatecrew/          backend package
  flow.py            the CrewAI Flow: research, rounds, judge, bias checks
  llm/               providers, CrewLLM adapter, fake model, cost ledger
  bias.py            A/B anonymization, swap and agreement metrics
  api.py             REST and SSE endpoints
  showcase.py        export recorded debates for the public site
evals/               30 motions and the eval harness
frontend/            Next.js dashboard
tests/               pytest suite (no API key needed)
```

## Setup

### Docker

```bash
git clone https://github.com/striderzz/DebateCrew-AgentOps
cd DebateCrew-AgentOps
docker compose up --build
```

Open http://localhost:3000 and add your Anthropic key in Settings.

### Local

Python 3.12 and Node 22.

```bash
python -m venv .venv
.venv/Scripts/activate        # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn debatecrew.api:app --port 8000
```

```bash
cd frontend
npm ci
npm run dev
```

To try it without a key, set `DEBATECREW_FAKE_LLM=1` before starting the API. The fake model is deterministic and costs nothing. Its output is placeholder text, not a real debate.

### Tests and evals

```bash
pytest
ruff check .
python -m evals.run_eval --limit 2     # smoke run on real models
python -m evals.run_eval               # all 30 motions
```

### Publish recorded debates

The public site has no backend. Export finished debates, commit the files and deploy:

```bash
python -m debatecrew.showcase <debate-id> [<debate-id> ...]
```

The first id is featured on the home page. Debates made with the fake model are refused, and debates built from uploaded files are refused unless you pass `--include-uploads`. On Vercel, set the project's root directory to `frontend`.

## Results

Not measured yet. Every cell stays `—` until a real eval run fills it.

| Metric | Value |
|---|---|
| Judge accuracy on factual motions (n=12) | — |
| Swap consistency (n=30) | — |
| Cross-judge agreement and Cohen's kappa | — |
| Claims flagged unsupported / uncited | — |
| Cost per debate, with swap check | — |
| Latency p50 / p95 | — |

The harness writes `evals/results/latest.md` with these numbers.

## Limitations

- The judge is a language model. Swap consistency detects one kind of bias, not all of them
- Twelve factual motions are a small accuracy set
- Web evidence is limited to the snippets the search tool cites, not full pages
- Document retrieval is term overlap, not embeddings
- One process and SQLite: fine for one user, not built for concurrent teams

## Roadmap

- [x] CrewAI Flow, streaming dashboard, cost ledger, eval harness
- [x] In-app key management
- [x] Read-only showcase build
- [ ] First full eval run and published numbers
- [ ] Recorded debates on the public site
- [ ] Screenshots in this README

## Stretch goals

- Embedding retrieval for uploaded documents
- A panel of three judges with majority vote
- Human scoring mode to calibrate the judge against people

## Docs

- [INFO.md](INFO.md): system design, diagrams, trade-offs, glossary
- [INTERVIEW.md](INTERVIEW.md): pitches, questions and answers, resume bullets

## Related projects

Other work by the same author is at [github.com/striderzz](https://github.com/striderzz).

## Author

Hasan · [GitHub](https://github.com/striderzz) · [LinkedIn](https://linkedin.com/in/hasan-m-4b1bba315) · [Portfolio](https://striderzz.github.io/portfolio-website)

MIT license.
