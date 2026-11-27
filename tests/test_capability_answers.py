"""Shared answer mechanics; no providers, evidence adjudication or host imports."""
from types import SimpleNamespace

import pytest

from adkl.capability_answers import AnswerDelivery, AnswerPublication, select_presentation


def context():
    return SimpleNamespace(state={}, invocation_id="turn", agent_name="agent",
                           actions=SimpleNamespace(skip_summarization=False))


def test_selection_is_registered_and_provider_independent():
    args = dict(implementations={"help": {"custom"}}, overrides={})
    assert select_presentation("help", default="custom", **args).implementation == "custom"
    assert select_presentation("other", **args).implementation == "existing"
    args["overrides"] = {"help": "existing"}
    assert select_presentation("help", default="custom", **args).implementation == "existing"
    with pytest.raises(ValueError):
        select_presentation("other", default="custom", **args)
    args["overrides"] = {"typo": "custom"}
    with pytest.raises(ValueError):
        select_presentation("help", **args)


@pytest.mark.parametrize("mutation", ["turn", "capability", "response", "missing", "false"])
def test_publication_requires_matching_host_receipt(mutation):
    ctx = context()
    publication = AnswerPublication()
    publication.record(ctx, "help")
    response = {"published": True, "answer_owner": "help"}
    capability = "help"
    if mutation == "turn":
        ctx.invocation_id = "later"
    elif mutation == "capability":
        capability = "other"
    elif mutation == "response":
        response["answer_owner"] = "other"
    elif mutation == "missing":
        ctx.state.clear()
    else:
        response["published"] = False
    assert not publication.complete(ctx, capability, response)
    assert not ctx.actions.skip_summarization


def test_publication_does_not_claim_business_success():
    ctx = context()
    publication = AnswerPublication()
    publication.record(ctx, "help")
    assert publication.complete(ctx, "help", {
        "published": True, "answer_owner": "help", "status": "unverified",
    })
    assert ctx.actions.skip_summarization


@pytest.mark.parametrize("accepted", [False, True])
def test_delivery_recovers_once_without_rendering_or_retaining_answer(accepted):
    ctx = context()
    delivery = AnswerDelivery()
    payload = {"text": "Full answer"}
    delivery.stage(ctx, payload, "Full answer", owner="agent")
    payload["text"] = "mutated"
    assert ctx.state[delivery.items][0]["payload"]["text"] == "Full answer"
    ctx.state[delivery.emitted] = accepted
    assert delivery.finish(ctx) == (None if accepted else "Full answer")
    assert delivery.finish(ctx) is None
    assert not ctx.state[delivery.items] and not ctx.state[delivery.dirty]
    with pytest.raises(ValueError, match="already completed"):
        delivery.stage(ctx, {}, "Again", owner="agent")


def test_stale_or_other_agent_answer_does_not_leak_and_new_turn_resets_emitted():
    ctx = context()
    delivery = AnswerDelivery()
    delivery.stage(ctx, {}, "Prior answer", owner="agent")
    ctx.agent_name = "other"
    assert delivery.finish(ctx) is None
    ctx.agent_name = "agent"
    ctx.invocation_id = "next"
    assert delivery.finish(ctx) is None
    ctx.state[delivery.emitted] = True
    delivery.stage(ctx, {}, "New answer", owner="agent")
    assert delivery.finish(ctx) == "New answer"
