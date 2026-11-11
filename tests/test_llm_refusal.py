"""Tests for a model that declines a request (``stop_reason == "refusal"``).

Sonnet 5.5 and Opus 5.5 run safety classifiers that answer a declined request
with HTTP 200, ``stop_reason: "refusal"`` and an empty or partial reply. No
exception is raised, so every caller has to look at the stop reason itself.
Requests carry ``fallbacks: "default"`` (see ``test_llm_fallback``), so a
refusal that reaches the caller means every model in the chain declined.

What goes wrong without that check costs money: an empty reply reads as a
truncated one, and the resilient wrapper answers a truncation by sending the
same request again with a larger budget.
"""

from types import SimpleNamespace

import pytest

from app.services.llm.errors import LLMErrorCode


class _Delta:
    def __init__(self, text=None, stop_reason=None):
        if text is not None:
            self.text = text
        if stop_reason is not None:
            self.stop_reason = stop_reason
        self.type = "text_delta"


class _Event:
    def __init__(self, type_, delta):
        self.type = type_
        self.delta = delta


class _Stream:
    """Async context manager standing in for ``client.messages.stream()``."""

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
    output_tokens = 0


class _Response:
    stop_reason = "refusal"
    usage = _Usage()

    def __init__(self, text):
        self.content = [_Block(text)] if text else []


class _RefusingMessages:
    """Declines every request, after ``partial_text`` if one is given."""

    def __init__(self, partial_text=""):
        self.partial_text = partial_text
        self.calls: list[dict] = []

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        events = []
        if self.partial_text:
            events.append(_Event("content_block_delta", _Delta(text=self.partial_text)))
        events.append(_Event("message_delta", _Delta(stop_reason="refusal")))
        return _Stream(events)

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return _Response(self.partial_text)


class _RefusingClient:
    """One recorder behind both ``client.messages`` and ``client.beta.messages``."""

    def __init__(self, partial_text=""):
        self.messages = _RefusingMessages(partial_text)
        self.beta = SimpleNamespace(messages=self.messages)


async def _collect(generator) -> list[dict]:
    return [event async for event in generator]


def _error_codes(events: list[dict]) -> list:
    return [event["code"] for event in events if event["type"] == "error"]


@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.parametrize("partial_text", ["", '{"problem_name": "Ti'])
async def test_formulation_refusal_is_an_error_not_a_truncation(db_session, partial_text):
    from app.services.llm.formulation_service import generate_formulation

    client = _RefusingClient(partial_text)
    events = await _collect(
        generate_formulation(
            [{"role": "user", "content": "maximise output"}],
            "claude-sonnet-5-5",
            db=db_session,
            client=client,
        )
    )

    assert _error_codes(events) == [LLMErrorCode.CONTENT_MODERATION]
    assert not any(event["type"] == "truncation_warning" for event in events)
    assert not any(event["type"] == "formulation" for event in events)
    assert events[-1] == {"type": "done"}


# CONTRACT-TEST: a refusal is sent to Anthropic once. Treated as a truncation it
# is sent again at 2x and 4x max_tokens and then in chunks, all billed.
@pytest.mark.integration
@pytest.mark.asyncio
async def test_resilient_formulation_does_not_retry_a_refusal(db_session):
    from app.services.llm.formulation_service import generate_formulation_resilient

    client = _RefusingClient()
    events = await _collect(
        generate_formulation_resilient(
            [{"role": "user", "content": "maximise output"}],
            "claude-sonnet-5-5",
            user_message="maximise output",
            db=db_session,
            client=client,
        )
    )

    assert len(client.messages.calls) == 1
    assert _error_codes(events) == [LLMErrorCode.CONTENT_MODERATION]
    assert events[-1] == {"type": "done"}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_text_response_refusal_is_reported(db_session):
    from app.services.llm.formulation_service import generate_text_response

    client = _RefusingClient("The model is infeasible bec")
    events = await _collect(
        generate_text_response(
            [{"role": "user", "content": "why is this infeasible?"}],
            "claude-sonnet-5-5",
            db=db_session,
            client=client,
        )
    )

    assert _error_codes(events) == [LLMErrorCode.CONTENT_MODERATION]
    assert events[-1] == {"type": "done"}


# CONTRACT-TEST: JModel generation stops at a refusal. Its retry loop exists to
# fix a source that did not compile, and a refusal has no source.
@pytest.mark.asyncio
async def test_jmodel_generation_stops_at_a_refusal():
    from app.services.jmodel_generate import REFUSAL_MESSAGE, generate_jmodel

    client = _RefusingClient()
    outcome = await generate_jmodel(
        client=client,
        model="claude-sonnet-5-5",
        max_tokens=4096,
        description="pick an item",
        attachments=[],
    )

    assert len(client.messages.calls) == 1
    assert outcome.ok is False
    assert outcome.attempts == 1
    assert outcome.error_message == REFUSAL_MESSAGE
    assert outcome.input_tokens == 10
