"""Provider layer: stop_reason handling, citations, ledger and budget cap. No network."""

from types import SimpleNamespace as NS

import pytest
from pydantic import BaseModel

from debatecrew.llm import ledger
from debatecrew.llm.anthropic_provider import AnthropicProvider
from debatecrew.llm.base import BudgetExceededError, LLMRequest, RefusalError, TruncatedError
from debatecrew.llm.crew_llm import CrewLLM, _to_messages
from debatecrew.llm.fake import FakeProvider
from debatecrew.llm.openai_provider import OpenAIProvider


def _msg(stop="end_turn", text="hello", citations=None, searches=0):
    block = NS(type="text", text=text, citations=citations or [])
    usage = NS(input_tokens=100, output_tokens=50, cache_read_input_tokens=0, cache_creation_input_tokens=0,
               server_tool_use=NS(web_search_requests=searches))
    return NS(content=[block], usage=usage, stop_reason=stop, model="claude-haiku-5-5", stop_details=None)


class _Stream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


class _FakeAnthropic:
    def __init__(self, msgs):
        self.msgs = list(msgs)
        self.calls = []
        self.messages = NS(stream=self._stream)
        self.beta = NS(messages=NS(stream=self._beta_stream))

    def _stream(self, **params):
        self.calls.append(("stable", params))
        return _Stream(self.msgs.pop(0))

    def _beta_stream(self, **params):
        self.calls.append(("beta", params))
        return _Stream(self.msgs.pop(0))


def _req(model="claude-haiku-5-5", **kw):
    return LLMRequest(model=model, system="s", messages=[{"role": "user", "content": "hi"}], **kw)


def test_anthropic_success_and_citations():
    cite = NS(url="https://x.org", title="X", cited_text="fact")
    client = _FakeAnthropic([_msg(citations=[cite], searches=2)])
    res = AnthropicProvider("", client=client).complete(_req(web_search_max_uses=3))
    assert res.text == "hello" and res.web_searches == 2
    assert res.citations[0].url == "https://x.org"
    params = client.calls[0][1]
    assert params["tools"][0]["type"] == "web_search_20260209"
    assert "temperature" not in params


def test_anthropic_refusal_and_truncation_raise():
    with pytest.raises(RefusalError):
        AnthropicProvider("", client=_FakeAnthropic([_msg(stop="refusal")])).complete(_req())
    with pytest.raises(TruncatedError):
        AnthropicProvider("", client=_FakeAnthropic([_msg(stop="max_tokens")])).complete(_req())


def test_anthropic_pause_turn_is_continued():
    client = _FakeAnthropic([_msg(stop="pause_turn", text="part one "), _msg(text="part two")])
    res = AnthropicProvider("", client=client).complete(_req())
    assert res.text == "part one part two" and res.input_tokens == 200
    assert client.calls[1][1]["messages"][-1]["role"] == "assistant"


def test_judge_models_use_server_side_fallback_and_structured_output():
    client = _FakeAnthropic([_msg(text="{}")])
    AnthropicProvider("", client=client).complete(_req(model="claude-fable-5-2", json_schema={"type": "object"},
                                                       effort="high"))
    kind, params = client.calls[0]
    assert kind == "beta" and params["fallbacks"] == "default"
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["output_config"]["effort"] == "high"


def test_openai_provider_length_and_params():
    resp = NS(choices=[NS(message=NS(content="ok", refusal=None), finish_reason="stop")],
              usage=NS(prompt_tokens=10, completion_tokens=5), model="gpt-x")
    calls = []
    client = NS(chat=NS(completions=NS(create=lambda **p: calls.append(p) or resp)))
    out = OpenAIProvider("k", client=client).complete(_req(model="gpt-x", json_schema={"type": "object"}))
    assert out.text == "ok" and calls[0]["max_completion_tokens"] == 4096
    assert calls[0]["response_format"]["type"] == "json_schema"

    resp.choices[0].finish_reason = "length"
    with pytest.raises(TruncatedError):
        OpenAIProvider("k", client=client).complete(_req(model="gpt-x"))


def test_to_messages_merges_and_ends_on_user():
    system, msgs = _to_messages([
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "a"},
        {"role": "user", "content": "b"},
        {"role": "assistant", "content": "c"},
    ])
    assert system == "sys"
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"] == "a\n\nb"


class _Out(BaseModel):
    value: int


class _JsonProvider(FakeProvider):
    def complete(self, req):
        res = super().complete(req)
        res.text = '{"value": 7}'
        return res


def test_crew_llm_records_ledger_and_parses_structured_output():
    llm = CrewLLM(_JsonProvider(), model="fake-judge", role_tag="judge", debate_id="d1")
    out = llm.call([{"role": "user", "content": "go"}], response_model=_Out)
    assert out == _Out(value=7)
    rows = ledger.debate_costs("d1")
    assert len(rows) == 1 and rows[0].role == "judge" and rows[0].cost_usd == 0


class _TruncOnce(FakeProvider):
    def __init__(self):
        super().__init__()
        self.n = 0

    def complete(self, req):
        self.n += 1
        if self.n == 1:
            raise TruncatedError("cut")
        return super().complete(req)


def test_crew_llm_retries_once_with_more_room():
    p = _TruncOnce()
    llm = CrewLLM(p, model="fake-debater", role_tag="debater:pro:opening", max_tokens=100)
    assert llm.call("hi")
    assert p.calls[-1].max_tokens == 200


def test_budget_cap_blocks_calls(monkeypatch):
    monkeypatch.setattr(ledger, "month_spend", lambda: 41.0)
    llm = CrewLLM(FakeProvider(), model="fake-x", role_tag="debater", budget_usd=40)
    with pytest.raises(BudgetExceededError):
        llm.call("hi")
