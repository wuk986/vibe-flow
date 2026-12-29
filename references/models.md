# Capability tiers & dynamic model selection

`vibe-flow` never hardcodes vendor models in skills or roles. Every step declares an abstract **capability tier** (`fast`, `standard`, `strong`, `frontier`) and an **effort level** (`minimal`, `low`, `medium`, `high`, `max`).

## Mandatory discovery & selection protocol (all harnesses)

Before spawning the first subagent or worker (in Orca.dev, Herdr, Antigravity, Claude Code, Codex, OpenCode, T3 Code, etc.), the orchestrator **must** resolve concrete models once per run:

1. **Check local override first:** If `~/.config/vibe-flow/models.yml` exists, use its tier-to-model mapping.
2. **Discover available models & effort levels:** Query or inspect the active harness's available model list and supported thinking/effort levels (do not guess unavailable model IDs).
3. **Pick the most efficient model per tier:** Choose the **cheapest, fastest available model** that satisfies the tier's capability requirement — never use a flagship/frontier reasoning model for a `fast` or `standard` task (such as writing a `README.md`, small docs/chores, or routine worker steps).
4. **Always pass model & effort explicitly:** When launching a subagent or worker (e.g., Orca `worker-start --model ...`, Herdr, Antigravity, Claude Code), **always pass the resolved model (and effort if supported) explicitly**. Never leave `--model` unset, because harness defaults are often expensive flagship models.
5. **Log the resolved mapping:** Record the actual model + effort used in the hand-over / review report (`Models` section).

## Tier selection criteria & reference examples

Use the criteria below to classify whichever models the active harness exposes (the right-hand columns are non-binding examples as of current harnesses):

| Tier | Task profile & efficiency goal | Effort | Antigravity | Claude Code | Codex / OpenAI | OpenCode / T3 / Herdr / Local |
|---|---|---|---|---|---|---|
| `fast` | Incremental `documenter` updates / wiki sync, trivial docs/README, formatting, simple 1–2 file `chore`, mechanical fallback (`cli/vf.py` handles gate/scope/board at 0 tokens) | `minimal` / `low` | `gemini-helium` (`minimal`/`low`) | Haiku | mini / fast (`low`) | smallest fast model |
| `standard` | Routine `worker` implementation, initial/full `documenter`, `light` review, `/review` `audit` — best speed/cost workhorse | `medium` | `gemini-helium` (`medium`) | Sonnet (`medium`) | standard (`medium`) | balanced coding model |
| `strong` | `planner-*`, `full` review, `/review` `verify`, escalated worker — deep reasoning | `high` | `gemini-4-neon` (`high`) | Opus (`high`) | high reasoning (`high`) | strongest reasoning model |
| `frontier` | Optional: `risk/high` final review or cross-provider second pass | `high` / `max` | `gemini-4-carbon` (`medium`/`high`) or `gemini-4-neon` (`xhigh`) | highest Opus tier | highest reasoning model | fallback: `strong` + mandatory checklist |

### Notes on effort / thinking levels
- Map abstract effort (`minimal`, `low`, `medium`, `high`, `max`) to the closest level the chosen model supports (e.g., `xhigh` for `max`, or `low` when `minimal` is unsupported).
- If a harness or model exposes no effort setting, omit effort and use the model's default.
- For `risk/low` chores (e.g., docs/README changes), prefer `fast` (or `standard` with `low` effort) for the worker — never `strong` unless escalated.

## Escalation

A stuck role escalates **once per run** by one step:
- `fast` -> `standard`
- `standard` -> `strong`
- `strong` -> higher effort (or `frontier` if available)
- Never escalate a second time; if it fails again, stop with `❌` and report.

## Single-agent fallback

If the active harness does not support subagents (or the user runs a single local model):
1. Run the same phases sequentially in the main session.
2. Before starting any **review** phase, switch explicitly to reviewer perspective: ignore your own implementation memory and inspect only `vf diff` + the acceptance criteria + `REVIEW.md`.
3. Never skip `vf gate` or `vf scope`.

## Optional local override (`~/.config/vibe-flow/models.yml`)

```yaml
fast: gemini-helium
standard: gemini-helium
strong: gemini-4-neon
frontier: gemini-4-carbon
```
