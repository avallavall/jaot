"""Refusal fallback for Anthropic requests.

Sonnet 5.5 and Opus 5.5 run safety classifiers that can decline a request
(HTTP 200, ``stop_reason: "refusal"``), and a harmless request is sometimes
declined by mistake. With ``fallbacks: "default"`` the API answers such a
request with another model inside the same call, so the caller receives an
answer instead of a refusal. A refusal that still arrives means every model in
the chain declined; the callers report it (see ``formulation_service``).

The option is beta: it needs the ``server-side-fallback-2026-07-01`` header and
therefore the ``client.beta.messages`` resource. A model that does not support
it rejects the request, so it is sent only to the models listed here.
"""

from __future__ import annotations

from typing import Any

FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Models that take ``fallbacks: "default"`` according to Anthropic's migration
# guide. Not yet confirmed with a real request: the local API key was rejected.
_FALLBACK_MODELS = frozenset({"claude-sonnet-5-5", "claude-opus-5-5"})


def messages_api(client: Any, kwargs: dict[str, Any]) -> Any:
    """Return the Messages resource to call for *kwargs*, mutating it in place.

    For a model with refusal fallback this adds the beta header and the
    ``fallbacks`` field and returns ``client.beta.messages``. Any other model
    gets ``client.messages`` and an untouched request.
    """
    if kwargs.get("model") not in _FALLBACK_MODELS:
        return client.messages
    kwargs["betas"] = [FALLBACK_BETA]
    kwargs["fallbacks"] = "default"
    return client.beta.messages
