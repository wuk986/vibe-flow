# App Context (Big Picture)

> Keep this file concise (**<= 80 lines / ~3 KB**). Every `vibe-flow` role reads it before planning, coding, or reviewing so individual issues never drift away from the whole app. Update it in the same PR whenever an issue changes architecture or invariants.

## 1. Purpose & Users
- **What this app does:** <1–2 sentences>
- **Primary users / platforms:** <e.g., web + mobile, local desktop CLI, internal tool>

## 2. Architecture & Module Boundaries
- `<dir/module>`: <responsibility and boundary>
- `<dir/module>`: <responsibility and boundary>
- **Core data flow:** <input -> processing -> storage/output>

## 3. Hard Invariants (Must Never Break)
- **Auth & security:** <e.g., all write routes require session check>
- **Data & state:** <e.g., single source of truth, schema rules>
- **Error handling & logging:** <e.g., structured errors, no silent catches>
- **UI / UX conventions:** <e.g., shared component library, accessibility rules>

## 4. Shared Building Blocks (Reuse First)
- `<path/module>`: <reusable helper, API client, validator, or UI primitive>
- `<path/module>`: <shared auth/state/error utility>

## 5. Non-Goals & Constraints
- <what the app deliberately does NOT do>
- <key technical constraints, e.g. offline-first, zero external DB>
