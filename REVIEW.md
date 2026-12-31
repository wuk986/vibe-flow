# Review checklist

Used by the reviewer role. The item numbers 1–7 are stable: finding IDs and the fallback review's `Checklist` line refer to them. Each item applies a section of [PRINCIPLES.md](PRINCIPLES.md).

**Big picture (`CONTEXT:`):** before checking items 1–7, compare the change against the project's app context (`context` in `.vibe-flow.yml`, e.g. `docs/app-context.md`). Flag any violation of app-wide invariants, module boundaries, or architectural direction as must-fix.

1. **Acceptance**: every acceptance criterion, and every feedback point on resume, is met.
2. **Tests** (Test-first): every criterion has a test; a bug has a regression test that was red before the fix; no test was weakened, skipped, or deleted to reach green.
3. **Scope** (Surgical changes): every changed line traces back to the issue.
4. **Simplicity**: nothing speculative; no single-use abstraction; files approaching or exceeding the language line limit (`vf gate` / `vf size`) are split cleanly by responsibility.
5. **Single source** (Single source of truth / Rule of Three): nothing duplicates existing code, constants, types, or config; check any `vf dupes` soft warnings from `vf gate` (reuse existing `Shared Building Blocks`, consolidate on 3rd repetition, avoid premature abstractions).
6. **Consistency & Docs** (Surgical changes / Documentation): style, naming, and idiom match the surroundings; nothing the change orphaned is left behind; any touched or affected docs (`README`, `docs/`) remain compact, easy to understand, and free of gaps for changed interfaces or config.
7. **Failure modes**, high risk only (and whenever `vf security` flags a security warning on `low`/`normal` risk — evaluate whether `CRITICAL` -> `risk/high` applies; when a security trigger fires, `roles/reviewer-security.md` also runs in parallel with an attacker mindset): for each high-risk criterion the issue meets (CONVENTIONS.md, Risk), play its failure modes through: attack paths and permission bypass; injection/XSS/path-traversal sinks; data loss on abort or a partial migration; races and stale caches; breaking existing callers of a public interface. Each failure mode needs a test that covers it; a missing one is must-fix.
