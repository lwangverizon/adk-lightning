# Capability answer lifecycle

`adkl.capability_answers` supplies opt-in Python helpers for presentation
selection, answer ownership and staged text recovery. It is not a model router,
evidence validator, renderer or business authorization layer. It does not alter
`CapabilityDescriptor` or add a YAML/console switch. Native capability workflows
still execute through `CapabilityBindings`.

## Integration

1. At construction, call `select_presentation(capability, implementations=...,
   overrides=..., default=...)`. The host registers implementation keys and owns
   environment defaults. `existing` means the unchanged host path.
2. The host executes its business workflow and composes its answer once, using
   `adkl.structured_call` when appropriate. Schema, prompts, evidence, parser and
   rendering validation remain host inputs. No second formatting call is added.
3. For a staged answer, use `AnswerDelivery.stage(context, payload, fallback,
   owner=...)`. Register its state keys with the existing `WidgetSpec` and use
   `delivery.owned(context, item)` in the builder. Keys can adopt existing state
   registers. The payload is copied and a previous invocation's emitted marker
   is reset. One slot represents one primary answer; later same-turn staging
   replaces a pending answer, but staging after completion raises.
4. After yielding visible text or staging recovery, call
   `AnswerPublication.record(context, capability)`. Return `published=True` and
   `answer_owner=capability` in the native workflow result. In the after-tool
   callback call `publication.complete(context, tool.name, result)`. A matching
   host receipt is required before suppressing parent summarization. Domain
   continuation/suspension behavior remains a host callback.
5. After the existing outer widget flush, call `delivery.finish(context)`.
   A returned string is full text fallback; `None` means no additional text.
   Wrap text in native ADK content at the host boundary. Do not install another
   emitter, call this tail on cancellation, or mark emitted before sink acceptance.

Publication means the workflow owns the answer, including an unavailable answer;
it does not mean a transaction succeeded or a widget rendered. Delivery receipts
mean sink acceptance or text fallback, not browser verification. Invocation and
owner checks prevent stale/cross-agent release. These are trusted-host mechanics,
not protection against arbitrary code mutating session state.

## Relationship to existing APIs

`answer_presentation.select_answer` remains the separate extractive evidence
contract. These lifecycle helpers impose no exact-span checks and do not replace
that API. `widgets.emit_staged` remains the single emitter. The host supplies
business metadata, full fallback text and renderer/channel policy.

## Evidence

`tests/test_capability_answers.py` covers registration, rollback, forged/stale
publication, ownership, copied payloads and once-only recovery. Host integration
must also exercise native Runner completion, cancelled/failed sinks, retained
history and all served channel variants. Generic mechanics do not certify model
quality, domain grounding, UI rendering or deployed configuration.
