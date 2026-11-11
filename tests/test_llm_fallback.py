"""Tests for the refusal fallback sent with Anthropic requests.

``fallbacks: "default"`` lets the API answer a declined request with another
model inside the same call. It is a beta option: it needs its header, and so
the ``client.beta.messages`` resource. A model that does not support it
rejects the request, so the option must reach the shipped models and no other.
"""

import json

import pytest

from app.services.llm.fallback import FALLBACK_BETA, messages_api

FORMULATION = {
    "problem_name": "Tiny",
    "summary": "A single-variable problem used to exercise the request path.",
    "variables": [
        {
            "name": "x",
            "type": "integer",
            "lower_bound": 0,
            "upper_bound": 10,
            "description": "Units produced",
        }
    ],
    "constraints": [{"name": "cap", "expression": "x <= 5", "description": "Capacity limit"}],
    "objective": {"sense": "maximize", "expression": "2 * x", "description": "Maximize output"},
}


class _Delta:
    type = "text_delta"

    def __init__(self, text=None, stop_reason=None):
        if text is not None:
            self.text = text
        if stop_reason is not None:
            self.stop_reason = stop_reason


class _Event:
    def __init__(self, type_, delta):
        self.type = type_
        self.delta = delta


class _Stream:
    def __init__(self, events):
        self.events = events

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    def __aiter__(self):
        return self._iter()

    async def _iter(self):
        for event in self.events:
            yield event


class _Block:
    type = "text"

    def __init__(self, text):
        self.text = text


class _Usage:
    input_tokens = 10
    output_tokens = 5


class _Response:
    stop_reason = "end_turn"
    usage = _Usage()

    def __init__(self, text):
        self.content = [_Block(text)]


class _Messages:
    def __init__(self, reply_text):
        self.reply_text = reply_text
        self.calls: list[dict] = []

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        return _Stream(
            [
                _Event("content_block_delta", _Delta(text=self.reply_text)),
                _Event("message_delta", _Delta(stop_reason="end_turn")),
            ]
        )

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return _Response(self.reply_text)


class _Beta:
    def __init__(self, reply_text):
        self.messages = _Messages(reply_text)


class _Client:
    """Separate recorders, so a test can tell which resource a request used."""

    def __init__(self, reply_text):
        self.messages = _Messages(reply_text)
        self.beta = _Beta(reply_text)


# CONTRACT-TEST: the shipped models get the fallback through the beta resource.
# The plain resource would send the field without its header, which is a 400.
@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-opus-5-5"])
def test_a_shipped_model_gets_the_fallback_on_the_beta_resource(model):
    client = _Client("")
    kwargs = {"model": model}

    api = messages_api(client, kwargs)

    assert api is client.beta.messages
    assert kwargs == {"model": model, "betas": [FALLBACK_BETA], "fallbacks": "default"}


# CONTRACT-TEST: any other model gets an untouched request. The model is an
# admin setting, and a model without fallback support rejects the field.
@pytest.mark.parametrize("model", ["claude-sonnet-5", "claude-opus-5", "claude-haiku-4-5", ""])
def test_any_other_model_gets_an_untouched_request(model):
    client = _Client("")
    kwargs = {"model": model}

    api = messages_api(client, kwargs)

    assert api is client.messages
    assert kwargs == {"model": model}


def _only_call(client: _Client) -> dict:
    """The single request, which must have gone to the beta resource."""
    assert client.messages.calls == []
    assert len(client.beta.messages.calls) == 1
    return client.beta.messages.calls[0]


def _assert_carries_the_fallback(call: dict) -> None:
    assert call["betas"] == [FALLBACK_BETA]
    assert call["fallbacks"] == "default"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_formulation_stream_carries_the_fallback(db_session):
    from app.services.llm.formulation_service import generate_formulation

    client = _Client(json.dumps(FORMULATION))
    events = [
        event
        async for event in generate_formulation(
            [{"role": "user", "content": "maximise output"}],
            "claude-sonnet-5-5",
            db=db_session,
            client=client,
        )
    ]

    _assert_carries_the_fallback(_only_call(client))
    assert any(event["type"] == "formulation" for event in events)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_text_stream_carries_the_fallback(db_session):
    from app.services.llm.formulation_service import generate_text_response

    client = _Client("a plain text explanation")
    events = [
        event
        async for event in generate_text_response(
            [{"role": "user", "content": "why is this infeasible?"}],
            "claude-opus-5-5",
            thinking=True,
            db=db_session,
            client=client,
        )
    ]

    _assert_carries_the_fallback(_only_call(client))
    assert {"type": "delta", "text": "a plain text explanation"} in events


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_chunk_request_carries_the_fallback(db_session):
    from app.schemas.llm import VARIABLES_CHUNK_SCHEMA
    from app.services.llm.chunked_generation import _generate_chunk

    client = _Client(json.dumps(FORMULATION))
    result, _usage = await _generate_chunk(
        [{"role": "user", "content": "maximise output"}],
        "claude-sonnet-5-5",
        VARIABLES_CHUNK_SCHEMA,
        "system prompt",
        db=db_session,
        client=client,
    )

    _assert_carries_the_fallback(_only_call(client))
    assert result == FORMULATION


@pytest.mark.asyncio
async def test_the_scenario_explanation_carries_the_fallback():
    from app.services.llm.explanation_service import explain_scenarios

    client = _Client("Demand drives the cost.")
    outcome = await explain_scenarios(
        client=client,
        model="claude-sonnet-5-5",
        max_tokens=1024,
        analysis={"scenarios": []},
    )

    _assert_carries_the_fallback(_only_call(client))
    assert outcome.text == "Demand drives the cost."


@pytest.mark.asyncio
async def test_jmodel_generation_carries_the_fallback():
    from app.services.jmodel_generate import generate_jmodel

    client = _Client("```jmodel\nvar x binary;\nmaximize obj: x;\n```")
    outcome = await generate_jmodel(
        client=client,
        model="claude-sonnet-5-5",
        max_tokens=4096,
        description="pick an item",
        attachments=[],
    )

    _assert_carries_the_fallback(_only_call(client))
    assert outcome.ok is True


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_model_without_fallback_uses_the_plain_resource(db_session):
    from app.services.llm.formulation_service import generate_formulation

    client = _Client(json.dumps(FORMULATION))
    async for _ in generate_formulation(
        [{"role": "user", "content": "maximise output"}],
        "claude-sonnet-5",
        db=db_session,
        client=client,
    ):
        pass

    assert client.beta.messages.calls == []
    assert len(client.messages.calls) == 1
    assert "fallbacks" not in client.messages.calls[0]
    assert "betas" not in client.messages.calls[0]
