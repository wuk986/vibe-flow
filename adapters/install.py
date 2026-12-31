#!/usr/bin/env python3
"""Cross-harness installer for vibe-flow skills & plugins (Python 3 stdlib only).

Installs vibe-flow across all detected agent harnesses on the machine (or in a
project) using symlinks on POSIX and directory junctions on Windows (no admin
privileges required). Because all links point to this single local clone,
`git pull` updates every agent at once.

- Antigravity receives a native plugin link (`~/.gemini/config/plugins/vibe-flow`)
  so all 6 skills are loaded as one namespaced plugin (and any legacy loose
  `~/.gemini/config/skills/vibe-flow-*` links are cleaned up automatically).
- All other harnesses (Agent-Skills standard, Claude Code, Codex, OpenCode,
  Cursor) receive per-skill links (`vibe-flow-<skill>`).

Usage:
  python adapters/install.py --scope user                 # auto-detect installed harnesses
  python adapters/install.py --scope user --agents all    # link into all known harness roots
  python adapters/install.py --scope user --agents claude,antigravity,agents
  python adapters/install.py --scope project              # ./.agents/skills + ./.claude/skills
  python adapters/install.py --scope user --status        # show installed status per harness
  python adapters/install.py --scope user --uninstall     # remove links from all harnesses
  python adapters/install.py --target <dir>               # custom single skills directory
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

SKILLS = ["setup", "issue", "work", "done", "review", "docs"]
PLUGIN_NAME = "vibe-flow"


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _safe_exists(path: Path) -> bool:
    try:
        return path.exists() or path.is_symlink()
    except OSError:
        return False


def user_harness_specs(home: Path | None = None) -> list[dict[str, object]]:
    """Return known user-level harness directories.

    `always=True` entries are always included in `auto` mode; others are included
    in `auto` mode when any of their `detect` directories exist on the machine.
    """
    h = (home or Path.home()).resolve()
    return [
        {
            "name": "agents",
            "label": "Agent-Skills standard (Orca, Codex, OpenCode, Herdr, T3)",
            "kind": "skills",
            "detect": [h / ".agents"],
            "dest": h / ".agents" / "skills",
            "always": True,
        },
        {
            "name": "claude",
            "label": "Claude Code",
            "kind": "skills",
            "detect": [h / ".claude"],
            "dest": h / ".claude" / "skills",
            "always": False,
        },
        {
            "name": "antigravity",
            "label": "Antigravity (native plugin)",
            "kind": "plugin",
            "detect": [h / ".gemini" / "config", h / ".gemini" / "antigravity"],
            "dest": h / ".gemini" / "config" / "plugins" / PLUGIN_NAME,
            "legacy_skills_dir": h / ".gemini" / "config" / "skills",
            "always": False,
        },
        {
            "name": "codex",
            "label": "Codex CLI",
            "kind": "skills",
            "detect": [h / ".codex"],
            "dest": h / ".codex" / "skills",
            "always": False,
        },
        {
            "name": "opencode",
            "label": "OpenCode",
            "kind": "skills",
            "detect": [h / ".config" / "opencode", h / ".opencode"],
            "dest": h / ".config" / "opencode" / "skills",
            "always": False,
        },
        {
            "name": "cursor",
            "label": "Cursor",
            "kind": "skills",
            "detect": [h / ".cursor"],
            "dest": h / ".cursor" / "skills",
            "always": False,
        },
    ]


def project_harness_specs(project_dir: Path | None = None) -> list[dict[str, object]]:
    """Return project-level skill directories so every agent in a shared worktree sees the skills."""
    p = (project_dir or Path.cwd()).resolve()
    return [
        {
            "name": "agents",
            "label": "Project Agent-Skills (Antigravity, Orca, Codex, OpenCode, Herdr, T3)",
            "kind": "skills",
            "detect": [p],
            "dest": p / ".agents" / "skills",
            "always": True,
        },
        {
            "name": "claude",
            "label": "Project Claude Code",
            "kind": "skills",
            "detect": [p],
            "dest": p / ".claude" / "skills",
            "always": True,
        },
    ]


def resolve_targets(
    scope: str,
    agents_arg: str,
    target_arg: str = "",
    home: Path | None = None,
    project_dir: Path | None = None,
) -> list[dict[str, object]]:
    """Resolve list of target dicts (`name`, `label`, `kind`, `dest`, optional `legacy_skills_dir`)."""
    if target_arg:
        dest = Path(target_arg).expanduser().resolve()
        return [{"name": "custom", "label": "Custom target", "kind": "skills", "dest": dest}]

    specs = project_harness_specs(project_dir) if scope == "project" else user_harness_specs(home)
    by_name = {str(s["name"]): s for s in specs}

    mode = agents_arg.strip().lower()
    selected: list[dict[str, object]] = []
    if mode == "all":
        selected = list(specs)
    elif mode == "auto":
        for spec in specs:
            detect_paths = spec["detect"]
            assert isinstance(detect_paths, list)
            if spec["always"] or any(_safe_exists(dp) for dp in detect_paths):
                selected.append(spec)
    else:
        requested = [part.strip().lower() for part in mode.split(",") if part.strip()]
        unknown = [r for r in requested if r not in by_name]
        if unknown:
            valid = ", ".join(by_name.keys())
            raise ValueError(f"Unknown agent(s): {', '.join(unknown)}. Valid for --scope {scope}: {valid}")
        selected = [by_name[r] for r in requested]

    seen_dirs: set[str] = set()
    targets: list[dict[str, object]] = []
    for spec in selected:
        dest = spec["dest"]
        assert isinstance(dest, Path)
        key = str(dest).lower() if os.name == "nt" else str(dest)
        if key in seen_dirs:
            continue
        seen_dirs.add(key)
        targets.append(dict(spec))
    return targets


def create_link(src: Path, dst: Path) -> None:
    if _safe_exists(dst):
        remove_link(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        # Directory junction works on Windows without admin/Developer Mode
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    else:
        dst.symlink_to(src, target_is_directory=True)


def remove_link(dst: Path) -> None:
    if not _safe_exists(dst):
        return
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "rmdir", str(dst)], check=True, capture_output=True)
    else:
        dst.unlink()


def print_status(
    scope: str,
    prefix: str,
    home: Path | None = None,
    project_dir: Path | None = None,
    target_arg: str = "",
) -> int:
    targets = resolve_targets(scope, "all", target_arg=target_arg, home=home, project_dir=project_dir)
    print(f"vibe-flow skill/plugin status (scope={scope}, repo={repo_root()}):\n")
    for t in targets:
        name = str(t["name"])
        label = str(t["label"])
        kind = str(t["kind"])
        dest = t["dest"]
        assert isinstance(dest, Path)
        if kind == "plugin":
            ok = _safe_exists(dest / "plugin.json") and all(_safe_exists(dest / "skills" / s / "SKILL.md") for s in SKILLS)
            state = "OK (plugin)" if ok else "NOT INSTALLED"
            print(f"  [{state:13}] {name:12} ({label})")
            print(f"                  dir: {dest}")
        else:
            present = [s for s in SKILLS if _safe_exists(dest / f"{prefix}{s}")]
            missing = [s for s in SKILLS if s not in present]
            state = "OK" if not missing else ("PARTIAL" if present else "NOT INSTALLED")
            print(f"  [{state:13}] {name:12} ({label})")
            print(f"                  dir: {dest}")
            if missing and present:
                print(f"                  missing: {', '.join(missing)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    p = argparse.ArgumentParser(description="Install vibe-flow skills/plugins across all agent harnesses")
    p.add_argument("--scope", choices=["user", "project"], default="user")
    p.add_argument(
        "--agents",
        default="auto",
        help="Target harnesses: 'auto' (all detected + ~/.agents, default), 'all', or comma list (e.g. agents,claude,antigravity)",
    )
    p.add_argument("--target", default="", help="Custom single destination skills directory")
    p.add_argument("--prefix", default="vibe-flow-", help="Installed skill folder prefix")
    p.add_argument("--status", action="store_true", help="Show installation status across harnesses")
    p.add_argument("--uninstall", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    if args.status:
        return print_status(args.scope, args.prefix, target_arg=args.target)

    try:
        targets = resolve_targets(args.scope, args.agents, target_arg=args.target)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    root = repo_root()
    total_links = 0
    for t in targets:
        name = str(t["name"])
        label = str(t["label"])
        kind = str(t["kind"])
        dest = t["dest"]
        assert isinstance(dest, Path)

        print(f"[{name}] {label} -> {dest}")
        if kind == "plugin":
            # Clean up any legacy per-skill links so skills are never duplicated
            legacy_dir = t.get("legacy_skills_dir")
            if isinstance(legacy_dir, Path):
                for skill in SKILLS:
                    legacy_dst = legacy_dir / f"{args.prefix}{skill}"
                    if _safe_exists(legacy_dst):
                        print(f"  {'[dry-run] ' if args.dry_run else ''}cleanup {legacy_dst}")
                        if not args.dry_run:
                            remove_link(legacy_dst)
            if args.uninstall:
                if _safe_exists(dest) or args.dry_run:
                    print(f"  {'[dry-run] ' if args.dry_run else ''}remove {dest}")
                    if not args.dry_run:
                        remove_link(dest)
                        total_links += 1
            else:
                print(f"  {'[dry-run] ' if args.dry_run else ''}link   {dest} -> {root}")
                if not args.dry_run:
                    create_link(root, dest)
                    total_links += 1
        else:
            for skill in SKILLS:
                src = root / "skills" / skill
                dst = dest / f"{args.prefix}{skill}"
                if args.uninstall:
                    if _safe_exists(dst) or args.dry_run:
                        print(f"  {'[dry-run] ' if args.dry_run else ''}remove {dst}")
                        if not args.dry_run:
                            remove_link(dst)
                            total_links += 1
                else:
                    print(f"  {'[dry-run] ' if args.dry_run else ''}link   {dst} -> {src}")
                    if not args.dry_run:
                        create_link(src, dst)
                        total_links += 1

    if args.uninstall:
        print(f"\nRemoved vibe-flow from {len(targets)} harness target(s).")
    else:
        print(
            f"\nInstalled vibe-flow ({len(SKILLS)} skills) into {len(targets)} harness target(s)"
            f"{' (dry-run)' if args.dry_run else f' ({total_links} link(s))'}."
        )
        print(f"CLI path: python {root / 'cli' / 'vf.py'}")
        print("Tip: `git pull` in the vibe-flow repo updates all linked agents at once.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
