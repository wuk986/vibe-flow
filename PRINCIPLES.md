# Principles

Apply to every code change. Adapted from [andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills): caution over speed, verified over assumed.

## Think before coding

- Work without assumptions: what the issue and the code do not settle is a question for the user, presented with concrete answer options and the recommended option first.
- When a requirement has several readings, name them and ask.
- When a simpler approach meets the goal, say so before building the complex one.

## Simplicity

- Write the minimum code that meets the acceptance criteria. Build only what the issue asks for: features, options, and abstractions arrive when an issue needs them.
- Inline a single-use abstraction.
- Clear names that say what a thing is; small functions that do one thing; early returns over nesting.
- Keep code files modular and within the language's line limit (`max_file_lines` in `.vibe-flow.yml`, enforced by `vf gate`); split by responsibility before a file becomes unwieldy.
- Check: would a senior engineer call this overbuilt? Then cut it down.

## Surgical changes

- Every changed line traces back to the issue.
- Match the surrounding code: style, naming, idiom, comment density.
- Report unrelated problems you notice as follow-up suggestions and leave that code as it is.
- Remove what your own change orphaned; leave pre-existing dead code to its own issue.

## Single source of truth (Rule of Three)

- One meaning lives in one place. Before writing a helper, constant, type, or config value, check `Shared Building Blocks` in `docs/app-context.md` (and `vf graph`) and reuse what exists.
- **Rule of Three:** always reuse existing abstractions first; do not build speculative abstractions for one or two slightly different cases; extract and consolidate once logic genuinely repeats a third time (or duplicates an existing block flagged by `vf dupes`).
- Comments explain why; the code already says what.

## Test-first, goal-driven

- Turn the task into checkable goals: every acceptance criterion maps to a test.
- Bug: write a regression test that goes red on the bug, then fix until it is green. The test stays in the suite for good.
- Feature: test each acceptance criterion through the public interface; test behavior, not implementation details.
- Done means the full test suite and lint are green. Fix the code to reach green; tests change only when the issue changes the expected behavior.

## Documentation (compact, complete, clear)

- Keep every `README`, `docs/` page, and wiki page **as compact and informative as possible** — no fluff, no filler prose, no code narration.
- **Zero gaps:** prerequisites, setup, configuration, commands, and key workflows must be completely covered and stay in sync with every behavior change.
- **Easy to understand:** lead with a short TL;DR / Quickstart, use clear plain language for the target audience, and prefer tables, concrete examples, and diagrams over walls of text.
