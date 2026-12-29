#!/usr/bin/env python3
"""Cross-harness installer for vibe-flow skills (Python 3 stdlib only).

Installs skills into any Agent-Skills-compatible directory (Antigravity, Codex,
OpenCode, Orca.dev, T3 Code, Herdr, etc.) using symlinks on POSIX and directory
junctions on Windows (no admin privileges required).

Usage:
  python adapters/install.py --scope user       # ~/.agents/skills/vibe-flow-<skill>
  python adapters/install.py --scope project    # ./.agents/skills/vibe-flow-<skill>
  python adapters/install.py --target <dir>     # custom skills directory
  python adapters/install.py --scope user --uninstall
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

SKILLS = ["setup", "issue", "work", "done", "review", "docs"]


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def create_link(src: Path, dst: Path) -> None:
    if dst.exists() or dst.is_symlink():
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
    if not (dst.exists() or dst.is_symlink()):
        return
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "rmdir", str(dst)], check=True, capture_output=True)
    else:
        dst.unlink()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Install vibe-flow skills for any Agent-Skills harness")
    p.add_argument("--scope", choices=["user", "project"], default="user")
    p.add_argument("--target", default="", help="Custom destination skills directory")
    p.add_argument("--prefix", default="vibe-flow-", help="Installed skill folder prefix")
    p.add_argument("--uninstall", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    root = repo_root()
    if args.target:
        dest_root = Path(args.target).expanduser().resolve()
    elif args.scope == "project":
        dest_root = Path.cwd() / ".agents" / "skills"
    else:
        dest_root = Path.home() / ".agents" / "skills"

    for name in SKILLS:
        src = root / "skills" / name
        dst = dest_root / f"{args.prefix}{name}"
        if args.uninstall:
            print(f"{'[dry-run] ' if args.dry_run else ''}remove {dst}")
            if not args.dry_run:
                remove_link(dst)
        else:
            print(f"{'[dry-run] ' if args.dry_run else ''}link   {dst} -> {src}")
            if not args.dry_run:
                create_link(src, dst)

    if not args.uninstall:
        print(f"\nInstalled {len(SKILLS)} vibe-flow skills into {dest_root}.")
        print(f"CLI path: python {root / 'cli' / 'vf.py'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
