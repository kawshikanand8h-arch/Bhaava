# Editable voice direction

The director works on creative notes. A suggestion never calls the renderer.
An accepted suggestion changes the intended emotion field and retains the
structured brief for the next version. The original script remains separate.
Reject, restore manual, or edit the intention directly. New dialogue or
scene context invalidates the draft suggestions.

## Speech workspace

`DirectionService.contrast` requests two distinct provider emotions with
creative intentions, bounded explanations, optional opening and closing
sound events and qualitative confidence. Inputs are JSON data. The strict
schema has no script, tools, credentials or transport options. Only explicit
acceptance copies allowlisted fields. A second confirmation accepts the
edited scripts. An intention such as sarcasm has no direct provider tag.
Model explanations are untrusted advice. Live response quality is pending.

## Offline sources and validation

- Manual: the creator's text. No model is involved.
- Offline example: a deterministic, limited keyword lookup for the supplied
  English scene descriptions. For example, delay and exam scenes produce
  different notes. Unrecognized descriptions use a neutral starting point.
  This is not language understanding or live inference.
- Mock provider: an injected SDK-shaped test double. The offline workspace
  constructs no network client. The verified-live label is reserved for future
  authenticated, validated responses; no current path assigns it.

`DirectionService` caches validated suggestions by model, prompt revision,
exact dialogue, both descriptions and frozen capabilities. The SDK request
uses separate system instructions and JSON-encoded untrusted user data,
no tools, no credentials in the messages and no editable script in the
response schema. The reply must contain exactly `a` and `b`. Each includes
an allowed primary and nullable secondary emotion, delivery, pace, finite
0–1 creative intensity, emphasis, pause anchors and short explanation.
Intensity is not accuracy or confidence. Pydantic rejects unexpected fields
and invalid values. The local span check requires whole dialogue words or
phrases. Empty or oversized replies and provider errors leave manual controls
available. Recommendations do not execute code or alter configuration.

## Provider boundary

The [official chat guide](https://docs.sarvam.ai/api/token-factory/chat-completions)
documents `client.chat.completions_v2`, `sarvam-105b`, JSON Schema structured
output and `choices[0].message.content`. Tests inject that interface only.
`map_direction` intentionally returns advisory warnings and zero provider
settings: neither a speech mapping nor an emotion-to-frequency mapping is
verified. The fixture has a manually chosen frequency, not emotion controls.
The pair planner rejects equal effective settings even with different notes.

Before enabling 105B, verify account access, SDK version, cost limits,
timeouts and permitted scene handling. Only add supported control mappings
after checking the organizer guide. Keep model output out of spoken text.
Run `python -m pytest -q tests/unit/test_directions.py tests/integration/test_studio.py`
to exercise schema rejection, injected instructions, fallback, caching,
manual overrides and zero automatic synthesis.
