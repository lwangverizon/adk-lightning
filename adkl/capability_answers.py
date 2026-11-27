"""Capability answer ownership and delivery, independent of model and renderer.

These helpers do not retrieve evidence, execute tools, judge grounding, install a
second emitter or infer business success. Hosts supply authorized answers and
use their existing staged-widget pipeline. All state is JSON-compatible.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PresentationSelection:
    capability: str
    implementation: str


def select_presentation(
    capability: str,
    *,
    implementations: Mapping[str, Collection[str]],
    overrides: Mapping[str, str],
    default: str = "existing",
) -> PresentationSelection:
    """Resolve host configuration once, without adding discovery or inference.

    ``existing`` denotes the unchanged host path. Other keys are host registered;
    neither OpenUI nor any particular renderer is built into the SDK.
    """
    for name, implementation in overrides.items():
        if name not in implementations:
            raise ValueError(f"Unregistered capability presentation: {name}")
        if implementation != "existing" and implementation not in implementations[name]:
            raise ValueError(f"Unregistered presentation implementation: {implementation}")
    implementation = overrides.get(capability, default)
    if implementation != "existing" and implementation not in implementations.get(capability, ()):
        raise ValueError(f"Presentation not registered for capability: {capability}")
    return PresentationSelection(capability, implementation)


@dataclass(frozen=True)
class AnswerPublication:
    """An invocation-bound completion receipt, not a widget-delivery receipt.

    Call ``record`` only after providing visible text or staging text recovery.
    This is trusted host state, not an authorization boundary against host code.
    """

    key: str = "temp:adkl_answer_publication"

    def record(self, context: Any, capability: str) -> None:
        if not capability or not context.invocation_id:
            raise ValueError("Answer publication requires capability and invocation")
        context.state[self.key] = {
            "invocation": context.invocation_id,
            "name": capability,
            "published": True,
        }

    def owns(self, context: Any, capability: str, response: Any) -> bool:
        record = context.state.get(self.key)
        return bool(
            isinstance(response, Mapping)
            and response.get("published") is True
            and response.get("answer_owner") == capability
            and isinstance(record, Mapping)
            and record.get("published") is True
            and record.get("name") == capability
            and record.get("invocation") == context.invocation_id
        )

    def complete(self, context: Any, capability: str, response: Any) -> bool:
        """Suppress only the parent rewrite of this capability's owned answer."""
        if not self.owns(context, capability, response):
            return False
        context.actions.skip_summarization = True
        return True


@dataclass(frozen=True)
class AnswerDelivery:
    """One staged answer slot integrated with an existing widget emitter.

    Key overrides adopt existing host registers. ``finish`` runs after the outer
    emit attempt; emitted means sink acceptance, never browser rendering. It
    returns fallback text at most once. Cancellation must bypass this tail.
    """

    items: str = "adkl_answer_items"
    dirty: str = "temp:adkl_answer_dirty"
    emitted: str = "temp:adkl_answer_emitted"
    receipt: str = "temp:adkl_answer_delivery"

    def stage(self, context: Any, payload: Any, fallback: str, *, owner: str) -> None:
        if not owner or not context.invocation_id or not isinstance(fallback, str) or not fallback.strip():
            raise ValueError("Answer staging requires owner, invocation and fallback text")
        receipt = context.state.get(self.receipt) or {}
        if receipt.get("invocation") == context.invocation_id:
            raise ValueError("Answer delivery already completed this invocation")
        context.state[self.items] = [{
            "invocation": context.invocation_id,
            "owner": owner,
            "payload": deepcopy(payload),
            "fallback": fallback,
        }]
        context.state[self.dirty] = True
        context.state[self.emitted] = False

    def owned(self, context: Any, item: Any) -> bool:
        return bool(
            isinstance(item, Mapping)
            and item.get("invocation") == context.invocation_id
            and item.get("owner") == context.agent_name
        )

    def finish(self, context: Any) -> str | None:
        items = context.state.get(self.items) or []
        if not items or not self.owned(context, items[0]):
            return None
        receipt = context.state.get(self.receipt) or {}
        if receipt.get("invocation") == context.invocation_id:
            return None
        accepted = context.state.get(self.emitted) is True
        context.state[self.receipt] = {
            "invocation": context.invocation_id,
            "status": "sink_accepted" if accepted else "text_fallback",
        }
        context.state[self.dirty] = False
        fallback = items[0]["fallback"]
        context.state[self.items] = []
        return None if accepted else fallback
