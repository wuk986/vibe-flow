# Capability tiers & model mapping

`vibe-flow` never hardcodes vendor model names in skills or roles. Every step uses one of four abstract **capability tiers**:

| Tier | Used for | Claude Code | Antigravity / Gemini | Codex / OpenAI | OpenCode / T3 Code / Herdr / Local |
|---|---|---|---|---|---|
| `fast` | Mechanical fallback (rare — `cli/vf.py` handles gate/scope/board at 0 tokens) | Haiku | Gemini Flash Lite / Flash | mini / fast | smallest fast model |
| `standard` | `worker`, `reviewer-work` (`light`), `reviewer-project` (`audit`) | Sonnet | Gemini Flash / Pro | standard | default coding model |
| `strong` | `planner-*`, `reviewer-work` (`full`), `reviewer-project` (`verify`) | Opus | Gemini Pro (High) | high reasoning | strongest reasoning model |
| `frontier` | Optional: `risk/high` final review or cross-provider second pass | Opus / highest tier | Gemini Pro (High/XHigh) or cross-provider | highest reasoning | fallback: `strong` + mandatory checklist |

## Effort levels

Abstract effort levels map to whatever reasoning control the active harness exposes (`low`, `medium`, `high`, `max`). If a harness or model has no effort setting, ignore effort and use the tier's default.

## Escalation

A stuck role escalates **once per run** by one step:
- `standard` -> `strong`
- `strong` -> higher effort (or `frontier` if configured)
- Never escalate a second time; if it fails again, stop with `❌` and report.

## Single-agent fallback

If the active harness does not support subagents (or the user runs a single local model):
1. Run the same phases sequentially in the main session.
2. Before starting any **review** phase, switch explicitly to reviewer perspective: ignore your own implementation memory and inspect only `vf diff` + the acceptance criteria + `REVIEW.md`.
3. Never skip `vf gate` or `vf scope`.

## Local override

Users can optionally place `~/.config/vibe-flow/models.yml` to pin specific model IDs per tier for their harness:

```yaml
fast: gemini-flash-lite
standard: claude-sonnet-4-6
strong: claude-opus-4-6
frontier: claude-opus-4-6
```
