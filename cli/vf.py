#!/usr/bin/env python3
"""vibe-flow deterministic CLI (Python 3 stdlib only, zero external dependencies).

Replaces LLM helper tasks and Bash-only scripts with fast, cross-platform,
0-token deterministic commands:
  config       Read .vibe-flow.yml (with AGENTS.md / CLAUDE.md fallback)
  state        Read/write per-worktree run state inside git-dir (clean working tree)
  hash         Compute deterministic working-tree + HEAD hash
  gate         Run test + lint + size + security + dupes guard, write gate.ok
  size         Check changed code files against language-aware line limits
  security     Scan diff for secrets, dangerous patterns, security triggers & dep audit
  dupes        Detect copy-paste code duplication (0-token soft warning)
  scope        Compare changed files against plan paths
  diff         Produce reviewer diff excluding lockfiles/binaries/assets
  conflicts    Detect file overlaps with other active issue worktrees
  graph        Run graphify status/summary/query/path/explain/update (auto-locates main checkout + JSON fallback)
  wait-checks  Poll PR CI checks & mergeability in one process (GitHub/Forgejo/Gitea)
  board        Board operations for GitHub Projects v2 and Forgejo/Gitea status labels
  board-facts  Collect board/git metrics once and export issue texts for /review
  docs-check   Check if commits/diff warrant a doc update & track last documented SHA
  wiki         Check, pull, sync, and push the repo's Forge wiki (GitHub/Forgejo/Gitea)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

STATUSES = ["Backlog", "In Progress", "Review", "Done"]
STATUS_LABEL_MAP = {
    "Backlog": "status/backlog",
    "In Progress": "status/in-progress",
    "Review": "status/review",
}
LABEL_STATUS_MAP = {v: k for k, v in STATUS_LABEL_MAP.items()}

EXCLUDED_DIFF_PATTERNS = [
    ":!package-lock.json",
    ":!pnpm-lock.yaml",
    ":!yarn.lock",
    ":!uv.lock",
    ":!Cargo.lock",
    ":!poetry.lock",
    ":!composer.lock",
    ":!*.min.js",
    ":!*.min.css",
    ":!*.map",
    ":!*.svg",
    ":!*.png",
    ":!*.jpg",
    ":!*.jpeg",
    ":!*.gif",
    ":!*.webp",
    ":!*.ico",
    ":!*.pdf",
    ":!*.woff",
    ":!*.woff2",
]


def run_cmd(
    cmd: list[str] | str,
    cwd: str | Path | None = None,
    shell: bool = False,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        shell=shell,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if check and proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"Command failed ({cmd}): {err}")
    return proc


def git(args: list[str], cwd: str | Path | None = None, check: bool = True) -> str:
    proc = run_cmd(["git", *args], cwd=cwd, check=check)
    return proc.stdout.strip()


def get_git_dir(worktree: Path) -> Path:
    raw = git(["rev-parse", "--git-dir"], cwd=worktree)
    p = Path(raw)
    return p if p.is_absolute() else (worktree / p).resolve()


def get_common_git_dir(worktree: Path) -> Path:
    raw = git(["rev-parse", "--git-common-dir"], cwd=worktree)
    p = Path(raw)
    return p if p.is_absolute() else (worktree / p).resolve()


def get_repo_root(cwd: Path) -> Path:
    return Path(git(["rev-parse", "--show-toplevel"], cwd=cwd)).resolve()


def get_default_branch(cwd: Path) -> str:
    proc = run_cmd(["git", "symbolic-ref", "refs/remotes/origin/HEAD"], cwd=cwd)
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip().split("/")[-1]
    for candidate in ("main", "master"):
        if run_cmd(["git", "rev-parse", "--verify", f"origin/{candidate}"], cwd=cwd).returncode == 0:
            return candidate
    return "main"


def parse_remote_url(cwd: Path) -> tuple[str, str, str]:
    """Return (host, owner, repo) from origin remote URL."""
    url = git(["remote", "get-url", "origin"], cwd=cwd)
    url = url.strip()
    if url.endswith(".git"):
        url = url[:-4]
    # SSH: git@host:owner/repo
    m = re.match(r"^[^@]+@([^:]+):([^/]+)/(.+)$", url)
    if m:
        return m.group(1), m.group(2), m.group(3)
    parsed = urllib.parse.urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) >= 2:
        return parsed.hostname or "", parts[-2], parts[-1]
    raise RuntimeError(f"Could not parse origin remote URL: {url}")


# ---------------------------------------------------------------------------
# Config (.vibe-flow.yml with fallback to AGENTS.md / CLAUDE.md)
# ---------------------------------------------------------------------------

CONFIG_KEY_MAP = {
    "forge": "forge",
    "board": "board",
    "test": "test",
    "lint": "lint",
    "kanban language": "kanban_language",
    "kanban_language": "kanban_language",
    "commit language": "commit_language",
    "commit_language": "commit_language",
    "default branch": "default_branch",
    "default_branch": "default_branch",
    "context": "context",
    "serial_gate": "serial_gate",
    "serial gate": "serial_gate",
    "max_file_lines": "max_file_lines",
    "max file lines": "max_file_lines",
    "max_file_lines_ext": "max_file_lines_ext",
    "security_audit": "security_audit",
    "security audit": "security_audit",
    "security_paths": "security_paths",
    "security paths": "security_paths",
    "dupe_min_lines": "dupe_min_lines",
    "dupe min lines": "dupe_min_lines",
    "docs_mode": "docs_mode",
    "docs mode": "docs_mode",
    "docs_dir": "docs_dir",
    "docs dir": "docs_dir",
    "docs_wiki": "docs_wiki",
    "docs wiki": "docs_wiki",
    "docs_wiki_target": "docs_wiki_target",
    "docs wiki target": "docs_wiki_target",
    "docs_language": "docs_language",
    "docs language": "docs_language",
    "graphify": "graphify",
}


def parse_simple_yaml(text: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = CONFIG_KEY_MAP.get(k.strip().lower(), k.strip().lower().replace(" ", "_"))
        val = v.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"', "`"):
            val = val[1:-1]
        data[key] = val
    return data


def parse_markdown_section(text: str) -> dict[str, str]:
    lines = text.splitlines()
    in_section = False
    data: dict[str, str] = {}
    for line in lines:
        if re.match(r"^##\s+vibe-flow\s*$", line.strip()):
            in_section = True
            continue
        if in_section and line.startswith("## "):
            break
        if in_section:
            m = re.match(r"^\s*-\s*([^:]+):\s*(.+?)\s*$", line)
            if m:
                key = CONFIG_KEY_MAP.get(m.group(1).strip().lower())
                if key:
                    val = m.group(2).strip()
                    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"', "`"):
                        val = val[1:-1]
                    data[key] = val
    return data


def load_config(repo_dir: Path) -> dict[str, str]:
    yml_path = repo_dir / ".vibe-flow.yml"
    if yml_path.is_file():
        cfg = parse_simple_yaml(yml_path.read_text(encoding="utf-8"))
        cfg["_source"] = str(yml_path)
        return cfg
    for md_name in ("AGENTS.md", "CLAUDE.md"):
        md_path = repo_dir / md_name
        if md_path.is_file():
            cfg = parse_markdown_section(md_path.read_text(encoding="utf-8"))
            if cfg:
                cfg["_source"] = str(md_path)
                return cfg
    return {}


def cmd_config(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    cfg = load_config(repo)
    if not cfg:
        print("ERROR: No .vibe-flow.yml or ## vibe-flow section found. Run /vibe-flow:setup.", file=sys.stderr)
        return 1
    print(json.dumps(cfg, indent=2, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# State (stored inside git-dir so the worktree stays 100% clean)
# ---------------------------------------------------------------------------

def state_file(worktree: Path) -> Path:
    return get_git_dir(worktree) / "vibe-flow-state.json"


def gate_file(worktree: Path) -> Path:
    return get_git_dir(worktree) / "vibe-flow-gate.ok"


def read_state(worktree: Path) -> dict[str, Any]:
    sf = state_file(worktree)
    if not sf.is_file():
        return {}
    try:
        return json.loads(sf.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def write_state(worktree: Path, data: dict[str, Any]) -> None:
    sf = state_file(worktree)
    data["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    sf.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def cmd_state(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    if args.action == "get":
        print(json.dumps(read_state(wt), indent=2, ensure_ascii=False))
        return 0
    if args.action == "clear":
        for p in (state_file(wt), gate_file(wt)):
            if p.is_file():
                p.unlink()
        print("CLEARED")
        return 0
    if args.action == "set":
        data = read_state(wt)
        for item in args.kv or []:
            if "=" not in item:
                print(f"Invalid key=value: {item}", file=sys.stderr)
                return 2
            k, v = item.split("=", 1)
            if v.lower() in ("true", "false"):
                data[k] = v.lower() == "true"
            elif v.isdigit():
                data[k] = int(v)
            else:
                data[k] = v
        write_state(wt, data)
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    return 2


# ---------------------------------------------------------------------------
# Hash
# ---------------------------------------------------------------------------

def compute_worktree_hash(worktree: Path) -> str:
    h = hashlib.sha256()
    head = git(["rev-parse", "HEAD"], cwd=worktree, check=False)
    h.update(f"HEAD:{head}\n".encode("utf-8"))
    diff = run_cmd(["git", "diff", "HEAD"], cwd=worktree).stdout
    h.update(diff.encode("utf-8", errors="replace"))
    untracked = run_cmd(
        ["git", "ls-files", "--others", "--exclude-standard"], cwd=worktree
    ).stdout.splitlines()
    for rel in sorted(untracked):
        p = worktree / rel
        if p.is_file():
            h.update(f"UNTRACKED:{rel}\n".encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()


def cmd_hash(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    print(compute_worktree_hash(wt))
    return 0


# ---------------------------------------------------------------------------
# Gate (deterministic test + lint runner with hash-bound gate.ok)
# ---------------------------------------------------------------------------

FAILURE_LINE_RE = re.compile(
    r"(FAILED|ERROR|FAIL\b|AssertionError|Traceback|error\[|error TS|\bE\s{3,}|:\d+:\d+:|\bFAIL:)",
    re.IGNORECASE,
)


def extract_failures(output: str, limit: int = 20) -> tuple[str, list[str]]:
    lines = [ln.rstrip() for ln in output.splitlines() if ln.strip()]
    matched = [ln for ln in lines if FAILURE_LINE_RE.search(ln)]
    if not matched:
        matched = lines[-limit:]
    selected = matched[:limit]
    reason = selected[0][:140] if selected else "command failed"
    return reason, selected


def extract_counts(output: str) -> str:
    patterns = [
        r"\d+\s+passed(?:,\s+\d+\s+failed)?(?:,\s+\d+\s+skipped)?",
        r"Tests:\s+[^\n]+",
        r"Ran\s+\d+\s+tests?\s+in\s+[^\n]+",
        r"Passed!\s+-\s+Failed:\s+\d+,\s+Passed:\s+\d+",
        r"Failed!\s+-\s+Failed:\s+\d+,\s+Passed:\s+\d+",
    ]
    for pat in patterns:
        m = re.search(pat, output)
        if m:
            return m.group(0).strip()
    return "see test output"


class GateLock:
    """Cross-platform exclusive lockfile in common git-dir for serial_gate."""

    def __init__(self, lock_path: Path, timeout: float = 600.0, stale_after: float = 1800.0) -> None:
        self.lock_path = lock_path
        self.timeout = timeout
        self.stale_after = stale_after
        self._acquired = False

    def __enter__(self) -> "GateLock":
        start = time.monotonic()
        while True:
            try:
                fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, f"{os.getpid()}\n".encode("utf-8"))
                finally:
                    os.close(fd)
                self._acquired = True
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.lock_path.stat().st_mtime
                    if age > self.stale_after:
                        self.lock_path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() - start >= self.timeout:
                    raise RuntimeError(f"Timed out waiting for gate lock: {self.lock_path}")
                time.sleep(0.5)

    def __exit__(self, *_: Any) -> None:
        if self._acquired:
            self.lock_path.unlink(missing_ok=True)
            self._acquired = False


def cmd_gate(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    cfg = load_config(wt)
    test_cmd = args.test or cfg.get("test", "")
    lint_cmd = args.lint if args.lint is not None else cfg.get("lint", "none")
    serial = args.serial or cfg.get("serial_gate", "").lower() in ("true", "1", "yes")

    if not test_cmd:
        print("RED\nReason: no test command configured (set test in .vibe-flow.yml or --test)")
        return 1

    current_hash = compute_worktree_hash(wt)
    gf = gate_file(wt)
    if not args.force and gf.is_file() and gf.read_text(encoding="utf-8").strip() == current_hash:
        print(f"GREEN\nCached: true\nHash: {current_hash[:12]}")
        return 0

    def _run_gate() -> int:
        test_proc = run_cmd(test_cmd, cwd=wt, shell=True)
        test_out = (test_proc.stdout or "") + "\n" + (test_proc.stderr or "")
        counts = extract_counts(test_out)

        if test_proc.returncode != 0:
            reason, failures = extract_failures(test_out, limit=args.max_lines)
            print("RED")
            print("Stage: test")
            print(f"Reason: {reason}")
            print("Failures:")
            for ln in failures:
                print(f"  {ln}")
            print(f"Counts: {counts}")
            return 1

        lint_status = "skipped"
        if lint_cmd and lint_cmd.lower() != "none":
            lint_proc = run_cmd(lint_cmd, cwd=wt, shell=True)
            lint_out = (lint_proc.stdout or "") + "\n" + (lint_proc.stderr or "")
            if lint_proc.returncode != 0:
                reason, failures = extract_failures(lint_out, limit=args.max_lines)
                print("RED")
                print("Stage: lint")
                print(f"Reason: {reason}")
                print("Failures:")
                for ln in failures:
                    print(f"  {ln}")
                print(f"Counts: test={counts}; lint=failed")
                return 1
            lint_status = "0 errors"

        size_ok, size_fails, size_warns = check_file_sizes(
            wt,
            base=args.base or "",
            max_lines_cfg=args.max_file_lines if args.max_file_lines is not None else cfg.get("max_file_lines", "auto"),
            ext_overrides_cfg=cfg.get("max_file_lines_ext", ""),
        )
        if not size_ok:
            print("RED")
            print("Stage: size")
            print(f"Reason: {size_fails[0]}")
            print("Failures:")
            for ln in size_fails[: args.max_lines]:
                print(f"  {ln}")
            print(f"Counts: test={counts}; lint={lint_status}; size={len(size_fails)} over limit")
            return 1

        sec_ok, sec_fails, sec_warns, sec_triggers = check_security(
            wt,
            base=args.base or "",
            audit_cmd=cfg.get("security_audit", "none"),
            security_paths_cfg=cfg.get("security_paths", ""),
        )
        if not sec_ok:
            print("RED")
            print("Stage: security")
            print(f"Reason: {sec_fails[0]}")
            print("Failures:")
            for ln in sec_fails[: args.max_lines]:
                print(f"  {ln}")
            print(f"Counts: test={counts}; lint={lint_status}; size=ok; security={len(sec_fails)} issue(s)")
            return 1

        dupes_warns = check_duplicates(
            wt,
            base=args.base or "",
            min_lines_cfg=cfg.get("dupe_min_lines", "8"),
        )

        gf.write_text(current_hash + "\n", encoding="utf-8")
        st = read_state(wt)
        st["gate_hash"] = current_hash
        write_state(wt, st)

        print("GREEN")
        dupes_summary = "ok" if not dupes_warns else f"{len(dupes_warns)} warning(s)"
        print(f"Counts: test={counts}; lint={lint_status}; size=ok; security=ok; dupes={dupes_summary}")
        if sec_triggers:
            print(f"Security-Review: REQUIRED ({'; '.join(sec_triggers)})")
        all_warns = size_warns + sec_warns + dupes_warns
        if all_warns:
            print("Warnings:")
            for w in all_warns:
                print(f"  {w}")
        print(f"Hash: {current_hash[:12]}")
        return 0

    if serial:
        lock_path = get_common_git_dir(wt) / "vibe-flow-gate.lock"
        with GateLock(lock_path):
            return _run_gate()
    return _run_gate()


# ---------------------------------------------------------------------------
# File-size guard (language-aware defaults, 80% soft warn, 100% hard fail, ratchet)
# ---------------------------------------------------------------------------

DEFAULT_MAX_LINES_BY_EXT: dict[str, int] = {
    # UI components
    ".tsx": 300, ".jsx": 300, ".vue": 300, ".svelte": 300, ".astro": 300,
    # Compact / scripting / modern languages
    ".py": 400, ".ts": 400, ".js": 400, ".mjs": 400, ".cjs": 400,
    ".go": 400, ".rb": 400, ".kt": 400, ".kts": 400, ".php": 400,
    ".sh": 400, ".bash": 400, ".ps1": 400, ".lua": 400, ".ex": 400, ".exs": 400,
    # Styles
    ".css": 400, ".scss": 400, ".sass": 400, ".less": 400,
    # Verbose / statically typed / systems languages
    ".cs": 500, ".java": 500, ".rs": 500, ".c": 500, ".cc": 500,
    ".cpp": 500, ".cxx": 500, ".h": 500, ".hpp": 500, ".swift": 500,
    ".dart": 500, ".scala": 500, ".m": 500, ".mm": 500, ".zig": 500, ".xaml": 500,
}

SIZE_EXCLUDED_DIR_PARTS = {
    "tests", "test", "__tests__", "spec", "specs",
    "migrations", "generated", "dist", "build", "vendor", "node_modules",
}

SIZE_EXCLUDED_FILE_RE = re.compile(
    r"(^test_.*|_test\.[^.]+$|\.(test|spec|generated|designer|g|min)\.[^.]+$|Tests?\.[^.]+$|\.pb\.go$)",
    re.IGNORECASE,
)


def parse_ext_overrides(raw: str) -> dict[str, int]:
    overrides: dict[str, int] = {}
    if not raw:
        return overrides
    for part in raw.split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        ext = k.strip().lower()
        if not ext.startswith("."):
            ext = "." + ext
        if v.strip().isdigit():
            overrides[ext] = int(v.strip())
    return overrides


def is_size_excluded(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    parts = norm.split("/")
    if any(p.lower() in SIZE_EXCLUDED_DIR_PARTS for p in parts[:-1]):
        return True
    return bool(SIZE_EXCLUDED_FILE_RE.search(parts[-1]))


def resolve_file_limit(rel_path: str, max_lines_cfg: str, ext_overrides: dict[str, int]) -> int | None:
    cfg = (max_lines_cfg or "auto").strip().lower()
    if cfg in ("none", "off", "false", "0"):
        return None
    ext = Path(rel_path).suffix.lower()
    if ext in ext_overrides:
        return ext_overrides[ext]
    if ext not in DEFAULT_MAX_LINES_BY_EXT:
        return None
    if cfg == "auto":
        return DEFAULT_MAX_LINES_BY_EXT[ext]
    if cfg.isdigit():
        return int(cfg)
    return DEFAULT_MAX_LINES_BY_EXT[ext]


def base_file_line_count(wt: Path, base_ref: str, rel_path: str) -> int:
    if not base_ref:
        return 0
    proc = run_cmd(["git", "show", f"{base_ref}:{rel_path}"], cwd=wt)
    if proc.returncode != 0:
        return 0
    return len(proc.stdout.splitlines())


def resolve_base_ref(wt: Path, explicit_base: str) -> str:
    if explicit_base:
        return explicit_base
    default_branch = get_default_branch(wt)
    for ref in (f"origin/{default_branch}", default_branch, "HEAD"):
        if run_cmd(["git", "rev-parse", "--verify", ref], cwd=wt).returncode == 0:
            return ref
    return ""


def check_file_sizes(
    wt: Path,
    base: str = "",
    max_lines_cfg: str = "auto",
    ext_overrides_cfg: str = "",
) -> tuple[bool, list[str], list[str]]:
    cfg = (max_lines_cfg or "auto").strip().lower()
    if cfg in ("none", "off", "false", "0"):
        return True, [], []

    base_ref = resolve_base_ref(wt, base)
    ext_overrides = parse_ext_overrides(ext_overrides_cfg)
    changed = sorted(worktree_changed_files(wt, base_ref)) if base_ref else []

    failures: list[str] = []
    warnings: list[str] = []

    for rel in changed:
        if is_size_excluded(rel):
            continue
        limit = resolve_file_limit(rel, cfg, ext_overrides)
        if limit is None:
            continue
        p = wt / rel
        if not p.is_file():
            continue
        try:
            lines = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            continue

        prev_lines = base_file_line_count(wt, base_ref, rel)
        soft_limit = int(limit * 0.8)

        if lines > limit:
            if prev_lines > limit and lines <= prev_lines:
                # Grandfathered (ratchet): existing oversized file did not grow
                continue
            if prev_lines > limit:
                failures.append(
                    f"{rel}: {lines} lines (limit {limit}, grew from {prev_lines} — grandfathered files must not grow)"
                )
            else:
                failures.append(
                    f"{rel}: {lines} lines (limit {limit} for {Path(rel).suffix.lower()} — split by responsibility)"
                )
        elif lines >= soft_limit and lines > prev_lines:
            warnings.append(
                f"{rel}: {lines}/{limit} lines (>=80%) — consider splitting before it hits the limit"
            )

    return (len(failures) == 0), failures, warnings


def cmd_size(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    cfg = load_config(wt)
    max_cfg = args.max_file_lines if args.max_file_lines is not None else cfg.get("max_file_lines", "auto")
    ok, failures, warnings = check_file_sizes(
        wt,
        base=args.base or "",
        max_lines_cfg=max_cfg,
        ext_overrides_cfg=cfg.get("max_file_lines_ext", ""),
    )
    if not ok:
        print("RED")
        for f in failures:
            print(f"  {f}")
        return 1
    print("GREEN")
    if warnings:
        print("Warnings:")
        for w in warnings:
            print(f"  {w}")
    return 0


# ---------------------------------------------------------------------------
# Security guard (0-token secret scan, dangerous pattern warnings, dep audit)
# ---------------------------------------------------------------------------

FORBIDDEN_SECRET_FILE_RE = re.compile(
    r"(^|/)(?:\.env(?:\.(?!example$|sample$|template$)[^/]+)?|id_rsa|id_ed25519|.*\.(?:pem|key|p12|pfx))$",
    re.IGNORECASE,
)

SECRET_PLACEHOLDER_RE = re.compile(
    r"(example|sample|template|placeholder|changeme|your[_-]|dummy|fake|test[_-]?key|xxxx|<[^>]+>|\$\{|os\.environ|process\.env|getenv)",
    re.IGNORECASE,
)

SECRET_LINE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|gho_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("provider-api-key", re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{20,}|sk_live_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{24,}|xox[baprs]-[A-Za-z0-9-]{10,})\b")),
    (
        "hardcoded-secret",
        re.compile(
            r"""\b(?:password|passwd|secret|api_key|apikey|access_token|private_key)\s*[:=]\s*["'][^"'\s]{12,}["']""",
            re.IGNORECASE,
        ),
    ),
]

DANGEROUS_CODE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("dynamic-eval", re.compile(r"\b(?:eval|exec)\s*\(|new\s+Function\s*\(")),
    ("shell-injection-risk", re.compile(r"shell\s*=\s*True|child_process\.exec\s*\(")),
    ("xss-html-sink", re.compile(r"dangerouslySetInnerHTML|\.innerHTML\s*=")),
    ("tls-verify-disabled", re.compile(r"verify\s*=\s*False|InsecureSkipVerify\s*:\s*true|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*['\"]0['\"]")),
    ("world-writable-chmod", re.compile(r"chmod\s+777\b|\b0o?777\b")),
    ("unsafe-block", re.compile(r"\bunsafe\s*\{")),
    ("sql-string-concat", re.compile(r"""(?:SELECT|INSERT|UPDATE|DELETE)\b[^\n]*(?:\+\s*[A-Za-z_]|\$\{)""", re.IGNORECASE)),
]

DEPENDENCY_MANIFEST_RE = re.compile(
    r"(^|/)(?:package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|pyproject\.toml|requirements[^/]*\.txt|uv\.lock|Cargo\.toml|Cargo\.lock|go\.mod|go\.sum|.*\.csproj|packages\.lock\.json|pom\.xml|build\.gradle(?:\.kts)?|Gemfile\.lock|composer\.lock)$",
    re.IGNORECASE,
)

DEFAULT_SECURITY_PATH_TOKENS = (
    "auth", "login", "logout", "session", "token", "jwt", "oauth", "oidc", "sso",
    "crypto", "cipher", "secret", "password", "passwd", "permission", "rbac", "acl",
    "policy", "payment", "billing", "checkout", "stripe", "webhook", "upload",
    "middleware", "sql", "sanitizer", "csrf", "cors", "tls", "ssl", "cert",
)


def _build_security_path_re(extra_cfg: str = "") -> re.Pattern[str]:
    tokens = list(DEFAULT_SECURITY_PATH_TOKENS)
    if extra_cfg:
        for tok in extra_cfg.split(","):
            cleaned = tok.strip()
            if cleaned:
                tokens.append(cleaned)
    escaped = "|".join(re.escape(t) for t in sorted(set(tokens)))
    return re.compile(rf"(?:^|[/\\._\-])(?:{escaped})(?:$|[/\\._\-])", re.IGNORECASE)


def _iter_added_lines(wt: Path, base_ref: str, rel_path: str) -> list[tuple[int, str]]:
    """Return (line_no, text) for added lines in git diff, or all lines if untracked."""
    tracked = run_cmd(["git", "ls-files", "--error-unmatch", rel_path], cwd=wt).returncode == 0
    if not tracked:
        p = wt / rel_path
        if not p.is_file():
            return []
        try:
            return list(enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1))
        except OSError:
            return []

    diff = run_cmd(["git", "diff", "-U0", base_ref, "--", rel_path], cwd=wt).stdout
    results: list[tuple[int, str]] = []
    cur_line = 0
    for ln in diff.splitlines():
        if ln.startswith("@@"):
            m = re.search(r"\+(\d+)", ln)
            if m:
                cur_line = int(m.group(1))
        elif ln.startswith("+") and not ln.startswith("+++"):
            results.append((cur_line, ln[1:]))
            cur_line += 1
    return results


def check_security(
    wt: Path,
    base: str = "",
    audit_cmd: str = "none",
    force_audit: bool = False,
    security_paths_cfg: str = "",
) -> tuple[bool, list[str], list[str], list[str]]:
    base_ref = resolve_base_ref(wt, base)
    changed = sorted(worktree_changed_files(wt, base_ref)) if base_ref else []
    sec_path_re = _build_security_path_re(security_paths_cfg)

    failures: list[str] = []
    warnings: list[str] = []
    manifest_changed = False
    sensitive_files: list[str] = []
    pattern_rules: list[str] = []

    for rel in changed:
        if FORBIDDEN_SECRET_FILE_RE.search(rel):
            failures.append(f"{rel}: forbidden secret/env file in worktree (remove and add to .gitignore)")
            continue
        if DEPENDENCY_MANIFEST_RE.search(rel):
            manifest_changed = True

        # Skip binary/non-text files
        p = wt / rel
        if not p.is_file():
            continue

        added = _iter_added_lines(wt, base_ref, rel) if base_ref else []
        is_test_or_doc = is_size_excluded(rel) or Path(rel).suffix.lower() in (".md", ".txt", ".rst")
        if not is_test_or_doc and sec_path_re.search(rel):
            sensitive_files.append(rel)

        for lineno, text in added:
            if not SECRET_PLACEHOLDER_RE.search(text):
                for rule_name, pat in SECRET_LINE_PATTERNS:
                    if pat.search(text):
                        failures.append(f"{rel}:{lineno}: potential {rule_name} detected (never commit secrets)")
                        break
            if not is_test_or_doc:
                for rule_name, pat in DANGEROUS_CODE_PATTERNS:
                    if pat.search(text):
                        if rule_name not in pattern_rules:
                            pattern_rules.append(rule_name)
                        warnings.append(
                            f"{rel}:{lineno}: security check ({rule_name}) — verify input validation/threat model (consider CRITICAL -> risk/high)"
                        )

    if audit_cmd and audit_cmd.lower() != "none" and (manifest_changed or force_audit):
        proc = run_cmd(audit_cmd, cwd=wt, shell=True)
        if proc.returncode != 0:
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
            reason, _ = extract_failures(out, limit=5)
            failures.append(f"security_audit failed: {reason}")

    triggers: list[str] = []
    if sensitive_files:
        shown = ", ".join(sensitive_files[:3])
        if len(sensitive_files) > 3:
            shown += f" (+{len(sensitive_files) - 3})"
        triggers.append(f"sensitive paths: {shown}")
    if pattern_rules:
        triggers.append(f"patterns: {', '.join(pattern_rules[:3])}")
    if manifest_changed:
        triggers.append("dependency manifest changed")

    return (len(failures) == 0), failures, warnings, triggers


def cmd_security(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    cfg = load_config(wt)
    audit_cmd = args.audit if args.audit is not None else cfg.get("security_audit", "none")
    ok, failures, warnings, triggers = check_security(
        wt,
        base=args.base or "",
        audit_cmd=audit_cmd,
        force_audit=args.force_audit,
        security_paths_cfg=cfg.get("security_paths", ""),
    )
    if not ok:
        print("RED")
        for f in failures:
            print(f"  {f}")
        if triggers:
            print(f"Security-Review: REQUIRED ({'; '.join(triggers)})")
        if warnings:
            print("Warnings:")
            for w in warnings:
                print(f"  {w}")
        return 1
    print("GREEN")
    if triggers:
        print(f"Security-Review: REQUIRED ({'; '.join(triggers)})")
    if warnings:
        print("Warnings:")
        for w in warnings:
            print(f"  {w}")
    return 0


# ---------------------------------------------------------------------------
# Duplication guard (0-token copy-paste soft warning, language-agnostic)
# ---------------------------------------------------------------------------

DUPE_SKIP_LINE_RE = re.compile(
    r"^(?://|#(?!!)|/\*|\*|\*/|--|<!--|import\b|from\s+\S+\s+import\b|use\s+\S|using\s+\S|#include\b|package\s+\S|require\s*\(|[\{\}\(\)\[\];,]+$|end$|fi$|done$)",
    re.IGNORECASE,
)


def _normalize_code_lines(path: Path) -> list[tuple[int, str]]:
    """Return [(orig_lineno, normalized_line)] stripping blanks, comments, imports, and bare braces."""
    try:
        if path.stat().st_size > 512_000:
            return []
        raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    result: list[tuple[int, str]] = []
    for idx, raw in enumerate(raw_lines, 1):
        norm = " ".join(raw.strip().split())
        if not norm or DUPE_SKIP_LINE_RE.match(norm):
            continue
        result.append((idx, norm))
    return result


def _is_dupe_candidate(rel: str) -> bool:
    return (not is_size_excluded(rel)) and (Path(rel).suffix.lower() in DEFAULT_MAX_LINES_BY_EXT)


def check_duplicates(
    wt: Path,
    base: str = "",
    min_lines_cfg: str = "8",
    max_warnings: int = 10,
) -> list[str]:
    cfg = (min_lines_cfg or "8").strip().lower()
    if cfg in ("none", "off", "false", "0"):
        return []
    min_lines = int(cfg) if cfg.isdigit() and int(cfg) >= 4 else 8

    base_ref = resolve_base_ref(wt, base)
    changed = [r for r in sorted(worktree_changed_files(wt, base_ref)) if _is_dupe_candidate(r)] if base_ref else []
    if not changed:
        return []

    tracked = run_cmd(["git", "ls-files"], cwd=wt).stdout.splitlines()
    untracked = run_cmd(["git", "ls-files", "--others", "--exclude-standard"], cwd=wt).stdout.splitlines()
    all_code_files = sorted({
        f.strip().replace("\\", "/")
        for f in tracked + untracked
        if f.strip() and _is_dupe_candidate(f.strip().replace("\\", "/"))
    })

    # Index normalized windows across all candidate code files
    file_lines: dict[str, list[tuple[int, str]]] = {}
    window_index: dict[str, list[tuple[str, int]]] = {}
    for rel in all_code_files:
        p = wt / rel
        if not p.is_file():
            continue
        norm_lines = _normalize_code_lines(p)
        if len(norm_lines) < min_lines:
            continue
        file_lines[rel] = norm_lines
        texts = [t for _, t in norm_lines]
        for i in range(len(texts) - min_lines + 1):
            h = hashlib.sha1("\n".join(texts[i : i + min_lines]).encode("utf-8")).hexdigest()
            window_index.setdefault(h, []).append((rel, i))

    warnings: list[str] = []
    seen_pairs: set[tuple[str, int, str, int]] = set()

    for rel in changed:
        norm_lines = file_lines.get(rel)
        if not norm_lines:
            continue
        texts = [t for _, t in norm_lines]
        i = 0
        while i <= len(texts) - min_lines:
            h = hashlib.sha1("\n".join(texts[i : i + min_lines]).encode("utf-8")).hexdigest()
            hits = window_index.get(h, [])
            best_match: tuple[str, int, int] | None = None
            for other_rel, j in hits:
                if other_rel == rel and abs(j - i) < min_lines:
                    continue
                if other_rel == rel and j < i:
                    continue  # report intra-file duplicate once in forward order
                other_lines = file_lines[other_rel]
                # Extend contiguous match beyond min_lines
                span = min_lines
                while (
                    i + span < len(texts)
                    and j + span < len(other_lines)
                    and texts[i + span] == other_lines[j + span][1]
                ):
                    span += 1
                if best_match is None or span > best_match[2]:
                    best_match = (other_rel, j, span)
            if best_match:
                other_rel, j, span = best_match
                s1, e1 = norm_lines[i][0], norm_lines[i + span - 1][0]
                s2, e2 = file_lines[other_rel][j][0], file_lines[other_rel][j + span - 1][0]
                key = (rel, s1, other_rel, s2)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    warnings.append(
                        f"dupes: {rel}:{s1}-{e1} duplicates {other_rel}:{s2}-{e2} ({span} normalized lines) — check Single source (reuse or Rule of Three)"
                    )
                i += span
            else:
                i += 1

    if len(warnings) > max_warnings:
        extra = len(warnings) - max_warnings
        warnings = warnings[:max_warnings] + [f"dupes: ... (+{extra} more duplicate block(s))"]
    return warnings


def cmd_dupes(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    cfg = load_config(wt)
    min_cfg = args.min_lines if args.min_lines is not None else cfg.get("dupe_min_lines", "8")
    warnings = check_duplicates(wt, base=args.base or "", min_lines_cfg=min_cfg)
    print("GREEN")
    if warnings:
        print("Warnings:")
        for w in warnings:
            print(f"  {w}")
    return 0


# ---------------------------------------------------------------------------
# Scope (0-token file comparison against plan)
# ---------------------------------------------------------------------------

PATH_TOKEN_RE = re.compile(r"[`'\"]?([A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-*]*)+)[`'\"]?")


def extract_plan_paths(plan_text: str) -> list[str]:
    paths: list[str] = []
    for m in PATH_TOKEN_RE.finditer(plan_text):
        cand = m.group(1).strip("./")
        if cand and not cand.startswith("http"):
            paths.append(cand)
    # Also pick bare filenames with extensions like README.md, CONVENTIONS.md
    for m in re.finditer(r"\b([A-Za-z0-9_.\-]+\.(?:md|py|ts|tsx|js|jsx|json|yml|yaml|sh|cs|go|rs|toml|html|css))\b", plan_text):
        paths.append(m.group(1))
    return sorted(set(paths))


def is_in_scope(changed: str, plan_paths: list[str]) -> bool:
    norm = changed.replace("\\", "/").lstrip("./")
    for p in plan_paths:
        p_norm = p.replace("\\", "/").lstrip("./").rstrip("/")
        if norm == p_norm:
            return True
        if p_norm.endswith("*"):
            if norm.startswith(p_norm[:-1]):
                return True
        if norm.startswith(p_norm + "/"):
            return True
        if "/" not in p_norm and Path(norm).name == p_norm:
            return True
    return False


def cmd_scope(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    base = args.base or f"origin/{get_default_branch(wt)}"
    plan_text = Path(args.plan_file).read_text(encoding="utf-8") if args.plan_file else (args.plan or "")
    plan_paths = extract_plan_paths(plan_text)

    changed_out = run_cmd(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=wt).stdout.splitlines()
    untracked = run_cmd(["git", "ls-files", "--others", "--exclude-standard"], cwd=wt).stdout.splitlines()
    all_changed = sorted({c.strip() for c in changed_out + untracked if c.strip()})

    if not all_changed:
        print("IN SCOPE (no changed files)")
        return 0

    outside = [f for f in all_changed if not is_in_scope(f, plan_paths)]
    if not outside:
        print(f"IN SCOPE ({len(all_changed)} files)")
        return 0

    print(f"OUT OF SCOPE ({len(outside)} of {len(all_changed)} changed files):")
    for f in outside:
        print(f"  {f}")
    return 0


# ---------------------------------------------------------------------------
# Diff (filtered for reviewers to avoid token-burning lockfiles/assets)
# ---------------------------------------------------------------------------

def cmd_diff(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    base = args.base or f"origin/{get_default_branch(wt)}"

    all_files = run_cmd(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=wt).stdout.splitlines()
    filtered_files = run_cmd(
        ["git", "diff", "--name-only", f"{base}...HEAD", "--", ".", *EXCLUDED_DIFF_PATTERNS],
        cwd=wt,
    ).stdout.splitlines()
    excluded = sorted(set(all_files) - set(filtered_files))

    if excluded:
        print(f"# Excluded noisy/binary files ({len(excluded)}): {', '.join(excluded)}")

    diff_args = ["git", "diff"]
    if args.stat:
        diff_args.append("--stat")
    diff_args.extend([f"{base}...HEAD", "--", ".", *EXCLUDED_DIFF_PATTERNS])
    proc = run_cmd(diff_args, cwd=wt)
    sys.stdout.write(proc.stdout)
    return proc.returncode


# ---------------------------------------------------------------------------
# Conflicts (parallel worktree file-overlap detection, 0 tokens)
# ---------------------------------------------------------------------------

def list_worktrees(cwd: Path) -> list[tuple[Path, str]]:
    out = run_cmd(["git", "worktree", "list", "--porcelain"], cwd=cwd).stdout
    result: list[tuple[Path, str]] = []
    for block in out.split("\n\n"):
        wt_path = ""
        wt_branch = ""
        for ln in block.splitlines():
            if ln.startswith("worktree "):
                wt_path = ln.split(" ", 1)[1].strip()
            elif ln.startswith("branch refs/heads/"):
                wt_branch = ln.removeprefix("branch refs/heads/").strip()
        if wt_path:
            result.append((Path(wt_path).resolve(), wt_branch))
    return result


def worktree_changed_files(wt: Path, base: str) -> set[str]:
    committed = run_cmd(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=wt).stdout.splitlines()
    unstaged = run_cmd(["git", "diff", "--name-only", "HEAD"], cwd=wt).stdout.splitlines()
    untracked = run_cmd(["git", "ls-files", "--others", "--exclude-standard"], cwd=wt).stdout.splitlines()
    return {f.strip().replace("\\", "/") for f in committed + unstaged + untracked if f.strip()}


def cmd_conflicts(args: argparse.Namespace) -> int:
    wt = Path(args.worktree).resolve()
    default_branch = get_default_branch(wt)
    base = args.base or (
        f"origin/{default_branch}"
        if run_cmd(["git", "rev-parse", "--verify", f"origin/{default_branch}"], cwd=wt).returncode == 0
        else default_branch
    )

    plan_text = Path(args.plan_file).read_text(encoding="utf-8") if args.plan_file else (args.plan or "")
    plan_paths = extract_plan_paths(plan_text) if plan_text else []
    own_files = worktree_changed_files(wt, base)

    overlaps: list[tuple[str, str, str]] = []
    for other_wt, other_branch in list_worktrees(wt):
        if other_wt == wt or not other_wt.is_dir():
            continue
        if other_branch in (default_branch, ""):
            continue
        other_files = worktree_changed_files(other_wt, base)
        for f in sorted(other_files):
            if f in own_files or (plan_paths and is_in_scope(f, plan_paths)):
                overlaps.append((f, other_branch, str(other_wt)))

    if not overlaps:
        print("NO CONFLICTS")
        return 0

    print(f"CONFLICTS ({len(overlaps)} overlapping file(s) with parallel worktrees):")
    for f, br, path in overlaps:
        print(f"  {f}  <-- active in branch {br} ({path})")
    return 1 if args.strict else 0


# ---------------------------------------------------------------------------
# Graph (graphify wrapper with main-checkout lookup, ~/.local/bin discovery,
#        staleness check, update, and 0-dependency Python JSON fallback)
# ---------------------------------------------------------------------------

def find_graph_root(worktree: Path) -> Path | None:
    """Return directory containing graphify-out/graph.json (worktree first, else main checkout)."""
    if (worktree / "graphify-out" / "graph.json").is_file():
        return worktree
    try:
        wts = list_worktrees(worktree)
        if wts:
            main_wt = wts[0][0]
            if (main_wt / "graphify-out" / "graph.json").is_file():
                return main_wt
    except Exception:
        pass
    return None


def find_main_checkout(worktree: Path) -> Path:
    """Return the main checkout root for a worktree (or worktree itself if not a git repo)."""
    try:
        wts = list_worktrees(worktree)
        if wts:
            return wts[0][0]
    except Exception:
        pass
    return worktree


def find_graphify_bin() -> str | None:
    """Locate graphify binary on PATH or standard uv/user tool bin directories."""
    found = shutil.which("graphify")
    if found:
        return found
    home = Path.home()
    candidates = [
        home / ".local" / "bin" / "graphify.exe",
        home / ".local" / "bin" / "graphify",
        home / ".cargo" / "bin" / "graphify.exe",
        home / ".cargo" / "bin" / "graphify",
    ]
    for cand in candidates:
        try:
            if cand.is_file():
                return str(cand)
        except OSError:
            continue
    return None


def _format_age(seconds: float) -> str:
    sec = max(0, int(seconds))
    if sec < 60:
        return f"{sec}s ago"
    if sec < 3600:
        return f"{sec // 60}m ago"
    if sec < 86400:
        return f"{sec // 3600}h ago"
    return f"{sec // 86400}d ago"


def _load_graph_json(graph_json: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    data = json.loads(graph_json.read_text(encoding="utf-8"))
    nodes = data.get("nodes", [])
    edges = data.get("links", data.get("edges", []))
    return (nodes if isinstance(nodes, list) else []), (edges if isinstance(edges, list) else [])


def _graph_commits_behind(graph_root: Path, graph_json: Path) -> int:
    try:
        mtime = int(graph_json.stat().st_mtime)
        proc = run_cmd(["git", "rev-list", "--count", f"--since=@{mtime}", "HEAD"], cwd=graph_root)
        if proc.returncode == 0 and proc.stdout.strip().isdigit():
            return int(proc.stdout.strip())
    except Exception:
        pass
    return 0


def _node_display(node: dict[str, Any]) -> tuple[str, str]:
    nid = str(node.get("id", ""))
    label = str(node.get("label") or node.get("name") or nid)
    src = str(node.get("source_file") or node.get("file") or node.get("path") or "")
    return label, src


def _fallback_graph_summary(graph_json: Path, limit: int = 12) -> str:
    nodes, edges = _load_graph_json(graph_json)
    deg: dict[str, int] = {}
    for e in edges:
        for key in ("source", "target"):
            val = e.get(key)
            if val is not None:
                k = str(val)
                deg[k] = deg.get(k, 0) + 1
    ranked = sorted(nodes, key=lambda n: deg.get(str(n.get("id", "")), 0), reverse=True)
    lines = [f"GRAPH_SUMMARY: {len(nodes)} nodes, {len(edges)} edges (top hubs):"]
    for n in ranked[:limit]:
        nid = str(n.get("id", ""))
        label, src = _node_display(n)
        d = deg.get(nid, 0)
        loc = f" [{src}]" if src else ""
        lines.append(f"  - {label}{loc} (degree={d})")
    return "\n".join(lines) + "\n"


def _fallback_graph_query(graph_json: Path, query_text: str, limit: int = 12) -> str:
    nodes, edges = _load_graph_json(graph_json)
    terms = [t.lower() for t in re.findall(r"[A-Za-z0-9_./-]+", query_text) if len(t) >= 2]
    by_id = {str(n.get("id", "")): n for n in nodes}
    adj: dict[str, list[str]] = {}
    for e in edges:
        s = str(e.get("source", ""))
        t = str(e.get("target", ""))
        if s and t:
            adj.setdefault(s, []).append(t)
            adj.setdefault(t, []).append(s)

    scored: list[tuple[int, dict[str, Any]]] = []
    for n in nodes:
        hay = " ".join(
            str(n.get(k, "")) for k in ("id", "label", "name", "source_file", "file", "path", "type", "community")
        ).lower()
        score = sum(2 if term in hay else 0 for term in terms)
        if score > 0:
            score += min(len(adj.get(str(n.get("id", "")), [])), 5)
            scored.append((score, n))

    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return f"GRAPH_QUERY (json-fallback): no matches for '{query_text}' ({len(nodes)} nodes searched)\n"

    lines = [f"GRAPH_QUERY (json-fallback, {len(scored)} matches for '{query_text}', showing top {min(limit, len(scored))}):"]
    for _, n in scored[:limit]:
        nid = str(n.get("id", ""))
        label, src = _node_display(n)
        neighbors = []
        for nb_id in adj.get(nid, [])[:4]:
            nb = by_id.get(nb_id)
            if nb:
                nb_label, _ = _node_display(nb)
                neighbors.append(nb_label)
        loc = f" [{src}]" if src else ""
        nb_str = f" -> {', '.join(neighbors)}" if neighbors else ""
        lines.append(f"  - {label}{loc}{nb_str}")
    return "\n".join(lines) + "\n"


def cmd_graph(args: argparse.Namespace) -> int:
    # Support --worktree both before and after graph_cmd (REMAINDER captures trailing flags)
    raw_args = list(args.graph_args or [])
    clean_args: list[str] = []
    wt_arg = args.worktree
    i = 0
    while i < len(raw_args):
        tok = raw_args[i]
        if tok == "--worktree" and i + 1 < len(raw_args):
            wt_arg = raw_args[i + 1]
            i += 2
            continue
        if tok.startswith("--worktree="):
            wt_arg = tok.split("=", 1)[1]
            i += 1
            continue
        clean_args.append(tok)
        i += 1
    args.graph_args = clean_args

    wt = Path(wt_arg).resolve()
    cfg = load_config(wt) or load_config(find_main_checkout(wt))
    mode = cfg.get("graphify", "auto").strip().lower()

    if mode == "off" and args.graph_cmd != "update":
        print("OFF: graphify disabled in .vibe-flow.yml")
        return 0

    graph_root = find_graph_root(wt)
    graphify_bin = find_graphify_bin()

    if args.graph_cmd == "update":
        main_root = find_main_checkout(wt)
        if not graphify_bin:
            print("NO_CLI: graphify not found on PATH or ~/.local/bin (install: uv tool install graphifyy)")
            return 1 if mode == "required" else 0
        proc = run_cmd([graphify_bin, "update", "."], cwd=main_root)
        if proc.stdout:
            sys.stdout.write(proc.stdout)
        if proc.stderr:
            sys.stderr.write(proc.stderr)
        if proc.returncode == 0 and (main_root / "graphify-out" / "graph.json").is_file():
            gjson = main_root / "graphify-out" / "graph.json"
            nodes, edges = _load_graph_json(gjson)
            print(f"GRAPH_UPDATED: {gjson} ({len(nodes)} nodes, {len(edges)} edges)")
        return proc.returncode

    if args.graph_cmd == "status":
        if not graph_root:
            if mode == "required":
                print("MISSING: graphify-out/graph.json not found (graphify: required; run 'vf graph update')")
                return 1
            print(
                "UNAVAILABLE: graphify-out/graph.json not found "
                "(not explicitly disabled — run 'vf graph update' to initialize or set 'graphify: off' in .vibe-flow.yml)"
            )
            return 0
        gjson = graph_root / "graphify-out" / "graph.json"
        nodes, edges = _load_graph_json(gjson)
        age = _format_age(time.time() - gjson.stat().st_mtime)
        behind = _graph_commits_behind(graph_root, gjson)
        runner = "cli" if graphify_bin else "json-fallback"
        print(f"AVAILABLE: {gjson} ({len(nodes)} nodes, {len(edges)} edges, updated {age}, runner={runner})")
        if behind >= 5:
            print(f"STALE: {behind} commit(s) newer than graph.json — run 'vf graph update'")
        return 0

    if not graph_root:
        if mode == "required":
            print("MISSING: graphify-out/graph.json not found (graphify: required; run 'vf graph update')")
            return 1
        print("NO_GRAPH: graphify-out/graph.json not found in worktree or main checkout (fall back to targeted grep)")
        return 0

    gjson = graph_root / "graphify-out" / "graph.json"
    if args.graph_cmd == "summary":
        sys.stdout.write(_fallback_graph_summary(gjson))
        return 0

    if graphify_bin:
        proc = run_cmd([graphify_bin, args.graph_cmd, *(args.graph_args or [])], cwd=graph_root)
        if proc.returncode == 0:
            if proc.stdout:
                sys.stdout.write(proc.stdout)
            if proc.stderr:
                sys.stderr.write(proc.stderr)
            return 0
        if args.graph_cmd != "query":
            if proc.stdout:
                sys.stdout.write(proc.stdout)
            if proc.stderr:
                sys.stderr.write(proc.stderr)
            return proc.returncode

    if args.graph_cmd == "query":
        query_text = " ".join(args.graph_args or []).strip()
        sys.stdout.write(_fallback_graph_query(gjson, query_text))
        return 0

    print("NO_CLI: graphify not found on PATH or ~/.local/bin (install: uv tool install graphifyy; fall back to targeted grep)")
    return 0


# ---------------------------------------------------------------------------
# Forgejo / Gitea HTTP helper
# ---------------------------------------------------------------------------

def forge_token(forge: str) -> str:
    env_var = "FORGEJO_TOKEN" if forge == "forgejo" else "GITEA_TOKEN"
    tok = os.environ.get(env_var, "")
    if not tok:
        raise RuntimeError(f"Environment variable {env_var} is not set.")
    return tok


def forge_api(
    host: str,
    forge: str,
    path: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
) -> Any:
    tok = forge_token(forge)
    url = f"https://{host}/api/v1/{path.lstrip('/')}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"token {tok}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            # Proxies such as Cloudflare block the default "Python-urllib" signature
            "User-Agent": "vibe-flow",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} on {method} {url}: {body[:300]}") from e


# ---------------------------------------------------------------------------
# Wait-checks (single-process CI poller, eliminates 20 LLM turns)
# ---------------------------------------------------------------------------

def poll_github_checks(pr: str, cwd: Path) -> tuple[str, list[str], str]:
    pr_proc = run_cmd(["gh", "pr", "view", pr, "--json", "mergeable"], cwd=cwd)
    mergeable = "UNKNOWN"
    if pr_proc.returncode == 0 and pr_proc.stdout.strip():
        mergeable = json.loads(pr_proc.stdout).get("mergeable", "UNKNOWN")

    chk = run_cmd(["gh", "pr", "checks", pr, "--json", "name,bucket"], cwd=cwd)
    if chk.returncode != 0:
        err = (chk.stderr + chk.stdout).lower()
        if "no checks reported" in err:
            return "NO_CI", [], mergeable
        return "ERROR", [chk.stderr.strip() or chk.stdout.strip()], mergeable

    items = json.loads(chk.stdout or "[]")
    if not items:
        return "NO_CI", [], mergeable
    failed = [i["name"] for i in items if i.get("bucket") in ("fail", "cancel")]
    pending = [i["name"] for i in items if i.get("bucket") == "pending"]
    if failed:
        return "FAILED", failed, mergeable
    if pending:
        return "PENDING", pending, mergeable
    return "PASSED", [], mergeable


def poll_forgejo_checks(
    host: str, owner: str, repo: str, forge: str, pr: str, elapsed: float
) -> tuple[str, list[str], str]:
    pr_data = forge_api(host, forge, f"repos/{owner}/{repo}/pulls/{pr}")
    raw_mergeable = pr_data.get("mergeable")
    if raw_mergeable is True:
        mergeable = "MERGEABLE"
    elif raw_mergeable is False and elapsed < 30:
        mergeable = "UNKNOWN"
    else:
        mergeable = "CONFLICTING"

    sha = pr_data.get("head", {}).get("sha", "")
    st = forge_api(host, forge, f"repos/{owner}/{repo}/commits/{sha}/status")
    if not st or st.get("total_count", 0) == 0:
        return "NO_CI", [], mergeable
    statuses = st.get("statuses") or []
    failed = [s.get("context", "?") for s in statuses if s.get("status") in ("error", "failure")]
    pending = [s.get("context", "?") for s in statuses if s.get("status") == "pending"]
    if failed:
        return "FAILED", failed, mergeable
    if pending:
        return "PENDING", pending, mergeable
    return "PASSED", [], mergeable


def cmd_wait_checks(args: argparse.Namespace) -> int:
    cwd = Path(args.worktree).resolve()
    cfg = load_config(cwd)
    forge = args.forge or cfg.get("forge", "github")
    host, owner, repo = parse_remote_url(cwd)

    start = time.monotonic()
    while True:
        elapsed = time.monotonic() - start
        if forge == "github":
            state, names, mergeable = poll_github_checks(args.pr, cwd)
        else:
            state, names, mergeable = poll_forgejo_checks(host, owner, repo, forge, args.pr, elapsed)

        if state == "NO_CI" and elapsed >= 60:
            print(f"NO_CI\nMergeable: {mergeable}")
            return 0
        if state == "PASSED" and mergeable != "UNKNOWN":
            print(f"PASSED\nMergeable: {mergeable}")
            return 0
        if state == "FAILED":
            print(f"FAILED\nChecks: {', '.join(names)}\nMergeable: {mergeable}")
            return 1
        if state == "ERROR":
            print(f"ERROR\nDetail: {', '.join(names)}\nMergeable: {mergeable}")
            return 1
        if elapsed >= args.timeout:
            print(f"PENDING\nChecks: {', '.join(names)}\nMergeable: {mergeable}")
            return 0
        time.sleep(min(args.interval, max(1, args.timeout - elapsed)))


# ---------------------------------------------------------------------------
# Board (GitHub Projects v2 optimized + Forgejo/Gitea REST status labels)
# ---------------------------------------------------------------------------

def gh_json(args: list[str], cwd: Path) -> Any:
    out = run_cmd(["gh", *args], cwd=cwd, check=True).stdout
    return json.loads(out) if out.strip() else None


def gh_status_field(project: str, owner: str, cwd: Path) -> dict[str, Any]:
    fields = gh_json(["project", "field-list", project, "--owner", owner, "--format", "json"], cwd)
    for f in fields.get("fields", []):
        if f.get("name") == "Status":
            return f
    raise RuntimeError(f"Status field not found on project {project}")


def cmd_board(args: argparse.Namespace) -> int:
    cwd = Path(args.repo).resolve()
    cfg = load_config(cwd)
    forge = args.forge or cfg.get("forge", "github")
    host, owner, repo = parse_remote_url(cwd)

    if forge == "github":
        return _board_github(args, cwd, owner, repo)
    return _board_forgejo(args, host, owner, repo, forge)


def _board_github(args: argparse.Namespace, cwd: Path, owner: str, repo: str) -> int:
    sub = args.board_cmd
    if sub == "init":
        title = args.title or repo
        projects = gh_json(["project", "list", "--owner", owner, "--limit", "500", "--format", "json"], cwd)
        number = None
        for p in projects.get("projects", []):
            if p.get("title") == title:
                number = str(p["number"])
                break
        if not number:
            created = gh_json(["project", "create", "--owner", owner, "--title", title, "--format", "json"], cwd)
            number = str(created["number"])
        run_cmd(["gh", "project", "link", number, "--owner", owner, "--repo", f"{owner}/{repo}"], cwd=cwd)
        sf = gh_status_field(number, owner, cwd)
        current = [o["name"] for o in sf.get("options", [])]
        if current != STATUSES:
            items = gh_json(["project", "item-list", number, "--owner", owner, "--limit", "1", "--format", "json"], cwd)
            if items.get("items"):
                print(
                    f"Board {number} has cards but its Status options are {current}, not {STATUSES}.",
                    file=sys.stderr,
                )
                return 1
            mutation = """
            mutation($fieldId: ID!) {
              updateProjectV2Field(input: {fieldId: $fieldId, singleSelectOptions: [
                {name: "Backlog", color: GRAY, description: "Described, not started"},
                {name: "In Progress", color: YELLOW, description: "Being worked on"},
                {name: "Review", color: BLUE, description: "Waiting for manual check"},
                {name: "Done", color: GREEN, description: "Checked, merged, closed"}
              ]}) { projectV2Field { ... on ProjectV2SingleSelectField { id } } }
            }"""
            run_cmd(
                ["gh", "api", "graphql", "-f", f"fieldId={sf['id']}", "-f", f"query={mutation}"],
                cwd=cwd,
                check=True,
            )
        print(number)
        return 0

    project = args.project or load_config(cwd).get("board", "")
    if not project:
        print("ERROR: project number required", file=sys.stderr)
        return 2

    if sub == "status":
        proj_id = gh_json(["project", "view", project, "--owner", owner, "--format", "json"], cwd)["id"]
        issue_url = gh_json(["issue", "view", args.issue, "--json", "url"], cwd)["url"]
        item_id = None
        for attempt in range(3):
            p = run_cmd(
                ["gh", "project", "item-add", project, "--owner", owner, "--url", issue_url, "--format", "json"],
                cwd=cwd,
            )
            if p.returncode == 0:
                item_id = json.loads(p.stdout)["id"]
                break
            if attempt == 2:
                raise RuntimeError(p.stderr.strip())
            time.sleep(2)
        # Single field-list call for both field_id and option_id
        sf = gh_status_field(project, owner, cwd)
        opt_id = next((o["id"] for o in sf.get("options", []) if o.get("name") == args.status), None)
        if not opt_id:
            print(f'Status "{args.status}" not found on board {project}', file=sys.stderr)
            return 1
        run_cmd(
            [
                "gh", "project", "item-edit",
                "--project-id", proj_id,
                "--id", item_id,
                "--field-id", sf["id"],
                "--single-select-option-id", opt_id,
            ],
            cwd=cwd,
            check=True,
        )
        print(f"#{args.issue} -> {args.status}")
        return 0

    if sub == "list":
        items = gh_json(
            ["project", "item-list", project, "--owner", owner, "--format", "json", "--limit", "500"],
            cwd,
        ).get("items", [])
        for it in items:
            content = it.get("content") or {}
            if content.get("type") != "Issue":
                continue
            st = it.get("status", "")
            if args.all:
                print(f"{st}\t{content.get('number')}\t{content.get('title')}")
            elif st == args.status:
                print(f"{content.get('number')}\t{content.get('title')}")
        return 0

    if sub == "remove":
        issue_url = gh_json(["issue", "view", args.issue, "--json", "url"], cwd)["url"]
        item_id = gh_json(
            ["project", "item-add", project, "--owner", owner, "--url", issue_url, "--format", "json"], cwd
        )["id"]
        run_cmd(["gh", "project", "item-delete", project, "--owner", owner, "--id", item_id], cwd=cwd, check=True)
        print(f"#{args.issue} removed from board")
        return 0

    return 2


def _board_forgejo(args: argparse.Namespace, host: str, owner: str, repo: str, forge: str) -> int:
    sub = args.board_cmd
    if sub == "init":
        print("none")
        return 0

    labels = forge_api(host, forge, f"repos/{owner}/{repo}/labels?limit=100") or []
    by_name = {lb["name"]: lb["id"] for lb in labels}

    if sub == "status":
        issue_data = forge_api(host, forge, f"repos/{owner}/{repo}/issues/{args.issue}")
        for lb in issue_data.get("labels", []):
            if lb["name"].startswith("status/"):
                forge_api(host, forge, f"repos/{owner}/{repo}/issues/{args.issue}/labels/{lb['id']}", method="DELETE")
        target_label = STATUS_LABEL_MAP.get(args.status)
        if target_label and target_label in by_name:
            forge_api(
                host, forge, f"repos/{owner}/{repo}/issues/{args.issue}/labels",
                method="POST", payload={"labels": [by_name[target_label]]},
            )
        print(f"#{args.issue} -> {args.status}")
        return 0

    if sub == "list":
        if args.all:
            issues = forge_api(host, forge, f"repos/{owner}/{repo}/issues?state=all&type=issues&limit=50") or []
            for it in issues:
                st = "Done" if it.get("state") == "closed" else next(
                    (LABEL_STATUS_MAP[lb["name"]] for lb in it.get("labels", []) if lb["name"] in LABEL_STATUS_MAP),
                    "none",
                )
                print(f"{st}\t{it['number']}\t{it['title']}")
            return 0
        if args.status == "Done":
            issues = forge_api(host, forge, f"repos/{owner}/{repo}/issues?state=closed&type=issues&limit=50") or []
        else:
            lbl = urllib.parse.quote(STATUS_LABEL_MAP[args.status], safe="")
            issues = forge_api(
                host, forge, f"repos/{owner}/{repo}/issues?state=open&type=issues&labels={lbl}&limit=50"
            ) or []
        for it in issues:
            print(f"{it['number']}\t{it['title']}")
        return 0

    if sub == "remove":
        issue_data = forge_api(host, forge, f"repos/{owner}/{repo}/issues/{args.issue}")
        for lb in issue_data.get("labels", []):
            if lb["name"].startswith("status/"):
                forge_api(host, forge, f"repos/{owner}/{repo}/issues/{args.issue}/labels/{lb['id']}", method="DELETE")
        print(f"#{args.issue} removed from board")
        return 0

    return 2


# ---------------------------------------------------------------------------
# Board-facts (single-pass /review data collector & metric calculator)
# ---------------------------------------------------------------------------

def parse_iso(ts: str | None) -> dt.datetime | None:
    if not ts:
        return None
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def fmt_duration(start: dt.datetime | None, end: dt.datetime | None) -> str:
    if not start or not end:
        return "-"
    secs = max(0.0, (end - start).total_seconds())
    hours = secs / 3600.0
    if hours < 24:
        return f"{int(round(hours))}h"
    return f"{hours / 24.0:.1f}d"


def analyze_issue_events(
    issue: dict[str, Any],
    status: str,
    open_issue_nums: set[int],
    now: dt.datetime,
) -> dict[str, Any]:
    labels = [lb["name"] if isinstance(lb, dict) else str(lb) for lb in issue.get("labels", [])]
    itype = next((lb for lb in labels if lb in ("bug", "feature", "chore")), "-")
    risk = next((lb.split("/", 1)[1] for lb in labels if lb.startswith("risk/")), "-")
    comments = issue.get("comments") or []

    started: dt.datetime | None = None
    review: dt.datetime | None = None
    feedback_rounds = 0
    fail_verdicts = 0

    for c in comments:
        body = (c.get("body") or "").strip()
        ts = parse_iso(c.get("createdAt") or c.get("created_at"))
        first_line = body.splitlines()[0] if body else ""
        if started is None and ("PLAN" in first_line or body.startswith("PLAN")):
            started = ts
        if review is None and (
            first_line.startswith("✅")
            or first_line.startswith("⏳")
            or re.search(r"^#+\s*(Hand-over|Übergabe)\b", body, re.MULTILINE)
        ):
            review = ts
        if "Feedback from manual check" in body:
            feedback_rounds += 1
        if first_line.startswith("❌"):
            fail_verdicts += 1

    done_ts = parse_iso(issue.get("closedAt") or issue.get("closed_at"))
    state = (issue.get("state") or "").lower()
    review_end = done_ts if done_ts else (now if state == "open" and review else None)

    deps = [
        int(m.group(1))
        for m in re.finditer(r"Depends on:\s*#(\d+)", issue.get("body") or "")
        if int(m.group(1)) in open_issue_nums
    ]

    return {
        "number": issue["number"],
        "title": issue.get("title", ""),
        "status": status,
        "state": state,
        "type": itype,
        "risk": risk,
        "started": started.date().isoformat() if started else "-",
        "review": review.date().isoformat() if review else "-",
        "done": done_ts.date().isoformat() if done_ts else "-",
        "time_in_progress": fmt_duration(started, review),
        "time_review": fmt_duration(review, review_end),
        "feedback": feedback_rounds,
        "fails": fail_verdicts,
        "open_deps": deps,
    }


def write_issue_markdown(issue: dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    num = issue["number"]
    labels = [lb["name"] if isinstance(lb, dict) else str(lb) for lb in issue.get("labels", [])]
    parts = [
        f"# #{num}: {issue.get('title', '')}",
        f"State: {issue.get('state', '')} | Labels: {', '.join(labels)}",
        "",
        issue.get("body") or "",
    ]
    for idx, c in enumerate(issue.get("comments") or [], 1):
        ts = c.get("createdAt") or c.get("created_at") or ""
        parts.extend(["", f"---", f"### Comment {idx} ({ts})", c.get("body") or ""])
    (out_dir / f"{num}.md").write_text("\n".join(parts) + "\n", encoding="utf-8")


def cmd_board_facts(args: argparse.Namespace) -> int:
    cwd = Path(args.repo).resolve()
    cfg = load_config(cwd)
    forge = args.forge or cfg.get("forge", "github")
    host, owner, repo = parse_remote_url(cwd)
    out_dir = Path(args.out_dir).resolve() if args.out_dir else None
    now = dt.datetime.now(dt.timezone.utc)

    status_map: dict[int, str] = {}
    if forge == "github":
        project = args.project or cfg.get("board", "")
        if project:
            items = gh_json(
                ["project", "item-list", project, "--owner", owner, "--format", "json", "--limit", "500"], cwd
            ).get("items", [])
            for it in items:
                c = it.get("content") or {}
                if c.get("type") == "Issue" and c.get("number"):
                    status_map[int(c["number"])] = it.get("status", "-")
        raw_issues = gh_json(
            ["issue", "list", "--state", "all", "--limit", "500", "--json", "number,title,state,labels,createdAt,closedAt"],
            cwd,
        ) or []
        open_prs = gh_json(
            ["pr", "list", "--state", "open", "--limit", "200", "--json", "number,title,headRefName,body"], cwd
        ) or []
    else:
        raw_issues = []
        page = 1
        while True:
            batch = forge_api(host, forge, f"repos/{owner}/{repo}/issues?state=all&type=issues&limit=50&page={page}") or []
            raw_issues.extend(batch)
            if len(batch) < 50:
                break
            page += 1
        for it in raw_issues:
            st = "Done" if it.get("state") == "closed" else next(
                (LABEL_STATUS_MAP[lb["name"]] for lb in it.get("labels", []) if lb["name"] in LABEL_STATUS_MAP),
                "-",
            )
            status_map[int(it["number"])] = st
        open_prs = forge_api(host, forge, f"repos/{owner}/{repo}/pulls?state=open&limit=50") or []

    # Filter scope
    scope = (args.scope or "all").strip()
    scoped_nums: set[int] | None = None
    if re.match(r"^#?\d+$", scope):
        scoped_nums = {int(scope.lstrip("#"))}
    elif scope.lower() != "all":
        low = scope.lower()
        scoped_nums = {
            int(it["number"])
            for it in raw_issues
            if low in (it.get("title") or "").lower()
            or any(low in (lb["name"] if isinstance(lb, dict) else str(lb)).lower() for lb in it.get("labels", []))
        }

    open_issue_nums = {int(it["number"]) for it in raw_issues if (it.get("state") or "").lower() == "open"}
    reviews_lines: list[str] = []
    issue_rows: list[dict[str, Any]] = []
    missing_risk: list[str] = []

    for it in raw_issues:
        num = int(it["number"])
        title = it.get("title") or ""
        if title.startswith("Review:"):
            created = (it.get("createdAt") or it.get("created_at") or "")[:10]
            reviews_lines.append(f"#{num} | {(it.get('state') or '').lower()} | {created}")
            continue
        if scoped_nums is not None and num not in scoped_nums:
            continue

        # Fetch full issue (body + comments) ONCE
        if forge == "github":
            full = gh_json(
                ["issue", "view", str(num), "--json", "number,title,body,state,labels,comments,createdAt,closedAt"],
                cwd,
            )
        else:
            full = forge_api(host, forge, f"repos/{owner}/{repo}/issues/{num}")
            full["comments"] = forge_api(host, forge, f"repos/{owner}/{repo}/issues/{num}/comments") or []

        if out_dir:
            write_issue_markdown(full, out_dir / "issues")

        row = analyze_issue_events(full, status_map.get(num, "-"), open_issue_nums, now)
        issue_rows.append(row)
        if row["risk"] == "-":
            missing_risk.append(f"#{num}")

    # Stale PRs, remote branches, worktrees & inconsistencies
    pr_by_issue: dict[int, list[int]] = {}
    stale: list[str] = []
    for pr in open_prs:
        pr_num = pr.get("number")
        body = pr.get("body") or ""
        head = pr.get("headRefName") or (pr.get("head") or {}).get("ref", "")
        closed_refs = [int(m.group(1)) for m in re.finditer(r"(?:Closes|Fixes|Resolves)\s+#(\d+)", body, re.I)]
        m_br = re.match(r"^(\d+)-", head)
        if m_br:
            closed_refs.append(int(m_br.group(1)))
        if not any(n in open_issue_nums for n in closed_refs):
            stale.append(f"PR #{pr_num} ({head}): no open issue")
        for n in closed_refs:
            pr_by_issue.setdefault(n, []).append(pr_num)

    remote_branches = run_cmd(["git", "branch", "-r"], cwd=cwd).stdout.splitlines()
    for br in remote_branches:
        b = br.strip().removeprefix("origin/")
        m = re.match(r"^(\d+)-", b)
        if m and int(m.group(1)) not in open_issue_nums:
            stale.append(f"branch origin/{b}: issue #{m.group(1)} closed")

    wt_out = run_cmd(["git", "worktree", "list", "--porcelain"], cwd=cwd).stdout
    for block in wt_out.split("\n\n"):
        wt_path = ""
        wt_branch = ""
        for ln in block.splitlines():
            if ln.startswith("worktree "):
                wt_path = ln.split(" ", 1)[1]
            elif ln.startswith("branch refs/heads/"):
                wt_branch = ln.removeprefix("branch refs/heads/")
        m = re.match(r"^(\d+)-", wt_branch)
        if m and int(m.group(1)) not in open_issue_nums:
            stale.append(f"worktree {wt_path} ({wt_branch}): issue #{m.group(1)} closed")

    inconsistent: list[str] = []
    for row in issue_rows:
        if row["status"] == "Review" and row["number"] not in pr_by_issue:
            inconsistent.append(f"#{row['number']}: status Review without open PR")
        if row["state"] == "closed" and row["status"] not in ("Done", "-"):
            inconsistent.append(f"#{row['number']}: closed but status is {row['status']}")

    print("BOARD")
    print("Issues:")
    for r in issue_rows:
        deps = ",".join(f"#{d}" for d in r["open_deps"]) or "-"
        print(
            f"  #{r['number']} | {r['status']} | {r['type']} | {r['risk']} | "
            f"{r['started']} | {r['review']} | {r['done']} | {r['time_in_progress']} | "
            f"{r['time_review']} | {r['feedback']} | {r['fails']} | {deps}"
        )
    print(f"Missing risk: {', '.join(missing_risk) if missing_risk else 'none'}")
    print("Reviews: " + ("; ".join(reviews_lines) if reviews_lines else "none"))
    print("Stale: " + ("; ".join(stale) if stale else "none"))
    print("Inconsistent: " + ("; ".join(inconsistent) if inconsistent else "none"))
    if out_dir:
        print(f"Exported: {out_dir / 'issues'}")
    return 0


# ---------------------------------------------------------------------------
# Docs-check (0-token doc-relevance trigger & incremental baseline tracker)
# ---------------------------------------------------------------------------

DOCS_INTERFACE_PATH_RE = re.compile(
    r"(^|/)(cli|cmd|commands|routes|router|api|endpoints|controllers|handlers|"
    r"pages|views|screens|skills|roles)/",
    re.IGNORECASE,
)

DOCS_CONFIG_FILES = {
    "package.json",
    "pyproject.toml",
    "cargo.toml",
    "go.mod",
    "composer.json",
    ".vibe-flow.yml",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    ".env.example",
}

DOCS_TEST_OR_DOC_RE = re.compile(
    r"(^|/)(__tests__|tests?|specs?|fixtures?|migrations?|docs?)/|"
    r"(\.test\.|\.spec\.|_test\.|^test_)|"
    r"\.(md|mdx|rst|txt|lock)$|"
    r"(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|uv\.lock|cargo\.lock|poetry\.lock)$",
    re.IGNORECASE,
)


def docs_state_file(repo: Path) -> Path:
    return get_common_git_dir(repo) / "vibe-flow-docs.json"


def read_docs_state(repo: Path) -> dict[str, Any]:
    sf = docs_state_file(repo)
    if not sf.is_file():
        return {}
    try:
        return json.loads(sf.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def write_docs_state(repo: Path, sha: str) -> None:
    sf = docs_state_file(repo)
    payload = {
        "last_sha": sha,
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    sf.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def analyze_docs_relevance(files: list[str], commit_messages: list[str]) -> tuple[bool, list[str], list[str]]:
    """Return (recommended, reasons, relevant_files) deterministically at 0 tokens."""
    reasons: list[str] = []
    relevant_files: list[str] = []

    for msg in commit_messages:
        if "BREAKING CHANGE" in msg or re.search(r"^[a-z]+(\([^)]+\))?!:", msg, re.MULTILINE):
            if "breaking change" not in reasons:
                reasons.append("breaking change")
        if re.search(r"^feat(\([^)]+\))?:", msg, re.MULTILINE):
            if "new feature commit" not in reasons:
                reasons.append("new feature commit")

    interface_hit = False
    config_hit = False
    for path in files:
        norm = path.replace("\\", "/").strip()
        if not norm:
            continue
        if DOCS_TEST_OR_DOC_RE.search(norm):
            continue
        base = norm.rsplit("/", 1)[-1].lower()
        if base in DOCS_CONFIG_FILES or base.startswith(("openapi.", "swagger.", "schema.")):
            config_hit = True
            relevant_files.append(norm)
        elif DOCS_INTERFACE_PATH_RE.search(norm):
            interface_hit = True
            relevant_files.append(norm)

    if interface_hit:
        reasons.append("public interface / UI / CLI change")
    if config_hit:
        reasons.append("config / dependency / schema change")

    return bool(reasons), reasons, relevant_files


def cmd_docs_check(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    if args.mark:
        target_ref = args.commit or "HEAD"
        sha = git(["rev-parse", target_ref], cwd=repo)
        write_docs_state(repo, sha)
        print(f"DOCS_MARKED: {sha[:12]}")
        return 0

    state = read_docs_state(repo)
    last_sha = args.since or state.get("last_sha", "")

    if args.commit:
        msg_proc = run_cmd(["git", "show", "-s", "--format=%B", args.commit], cwd=repo)
        if msg_proc.returncode != 0:
            raise RuntimeError(f"Could not inspect commit {args.commit}: {msg_proc.stderr.strip()}")
        files_proc = run_cmd(["git", "show", "--pretty=", "--name-only", args.commit], cwd=repo)
        files = [line.strip() for line in files_proc.stdout.splitlines() if line.strip()]
        messages = [msg_proc.stdout.strip()] if msg_proc.stdout.strip() else []
        recommended, reasons, relevant = analyze_docs_relevance(files, messages)
        print(f"Commit: {args.commit}")
        print(f"Changed-Files: {len(files)}")
        if recommended:
            print(f"Docs-Update: RECOMMENDED ({', '.join(reasons)})")
            if relevant:
                print(f"Relevant-Files: {', '.join(relevant[:10])}")
        else:
            print("Docs-Update: NONE")
        return 0

    if not last_sha:
        print("Last-Documented: none")
        print("Docs-Update: RECOMMENDED (no documentation baseline recorded yet)")
        return 0

    verify = run_cmd(["git", "cat-file", "-e", f"{last_sha}^{{commit}}"], cwd=repo)
    if verify.returncode != 0:
        print(f"Last-Documented: {last_sha[:12]} (unreachable)")
        print("Docs-Update: RECOMMENDED (recorded baseline commit not found in history)")
        return 0

    head_sha = git(["rev-parse", "HEAD"], cwd=repo)
    print(f"Last-Documented: {last_sha[:12]}")
    if head_sha == last_sha:
        print("Changed-Files: 0")
        print("Docs-Update: NONE")
        return 0

    files_out = git(["diff", "--name-only", f"{last_sha}..HEAD"], cwd=repo, check=False)
    files = [line.strip() for line in files_out.splitlines() if line.strip()]
    log_out = git(["log", "--format=%B%x1e", f"{last_sha}..HEAD"], cwd=repo, check=False)
    messages = [m.strip() for m in log_out.split("\x1e") if m.strip()]

    recommended, reasons, relevant = analyze_docs_relevance(files, messages)
    print(f"Changed-Files: {len(files)}")
    if recommended:
        print(f"Docs-Update: RECOMMENDED ({', '.join(reasons)})")
        if relevant:
            print(f"Relevant-Files: {', '.join(relevant[:10])}")
    else:
        print("Docs-Update: NONE")
    return 0


# ---------------------------------------------------------------------------
# Wiki (0-token Forge wiki status / pull / sync / push for GitHub/Forgejo/Gitea)
# ---------------------------------------------------------------------------

def derive_wiki_url(repo: Path, override_url: str = "") -> str:
    """Derive <repo>.wiki.git URL from origin remote (or use explicit override)."""
    if override_url and override_url.lower() not in ("none", "auto"):
        return override_url.strip()
    cfg = load_config(repo)
    cfg_target = cfg.get("docs_wiki_target", "").strip()
    if cfg_target and cfg_target.lower() not in ("none", "auto") and (
        "://" in cfg_target or cfg_target.startswith("git@") or cfg_target.endswith(".git")
    ):
        return cfg_target
    origin = git(["remote", "get-url", "origin"], cwd=repo).strip().rstrip("/")
    if origin.endswith(".wiki.git"):
        return origin
    if origin.endswith(".git"):
        return origin[:-4] + ".wiki.git"
    return origin + ".wiki.git"


def wiki_work_dir(repo: Path) -> Path:
    return get_common_git_dir(repo) / "vibe-flow-wiki"


def _git_noninteractive(args: list[str], cwd: str | Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )


def _wiki_page_name(rel_path: Path) -> str:
    """Convert relative markdown path (e.g. dev/setup.md) into flat Forge wiki page name."""
    parts = list(rel_path.with_suffix("").parts)
    if len(parts) == 1 and parts[0].lower() in ("readme", "index", "home"):
        return "Home"
    cleaned: list[str] = []
    for part in parts:
        if part.lower() in ("readme", "index") and len(parts) > 1:
            continue
        tokens = re.split(r"[-_\s]+", part)
        cleaned.append("-".join(t.capitalize() if t.islower() else t for t in tokens if t))
    name = "-".join(c for c in cleaned if c)
    return name or "Home"


def _wiki_pull_into_cache(repo: Path, wiki_url: str) -> Path:
    wdir = wiki_work_dir(repo)
    if (wdir / ".git").is_dir():
        _git_noninteractive(["remote", "set-url", "origin", wiki_url], cwd=wdir)
        fetch = _git_noninteractive(["fetch", "origin"], cwd=wdir)
        if fetch.returncode != 0:
            raise RuntimeError(f"Wiki fetch failed ({wiki_url}): {fetch.stderr.strip() or fetch.stdout.strip()}")
        # Reset to remote HEAD / master / main
        for ref in ("origin/HEAD", "origin/master", "origin/main"):
            chk = _git_noninteractive(["rev-parse", "--verify", ref], cwd=wdir)
            if chk.returncode == 0:
                _git_noninteractive(["reset", "--hard", ref], cwd=wdir)
                break
        return wdir

    if wdir.exists():
        shutil.rmtree(wdir)
    clone = _git_noninteractive(["clone", wiki_url, str(wdir)], cwd=repo)
    if clone.returncode != 0:
        raise RuntimeError(
            f"Wiki clone failed ({wiki_url}): {clone.stderr.strip() or clone.stdout.strip()}\n"
            "Hint: Enable Wiki in your repository settings and create the initial Home page once."
        )
    return wdir


def _wiki_commit_and_push(wdir: Path, message: str, push: bool = True) -> tuple[bool, str, int]:
    status = _git_noninteractive(["status", "--porcelain"], cwd=wdir)
    changed_lines = [l for l in status.stdout.splitlines() if l.strip()]
    if not changed_lines:
        return False, "", 0
    _git_noninteractive(["add", "-A"], cwd=wdir)
    commit = _git_noninteractive(["commit", "-m", message], cwd=wdir)
    if commit.returncode != 0:
        # Fallback identity if global git config is unavailable
        commit = _git_noninteractive(
            ["-c", "user.name=vibe-flow", "-c", "user.email=vibe-flow@local", "commit", "-m", message],
            cwd=wdir,
        )
        if commit.returncode != 0:
            raise RuntimeError(f"Wiki commit failed: {commit.stderr.strip() or commit.stdout.strip()}")
    sha = git(["rev-parse", "--short", "HEAD"], cwd=wdir)
    if push:
        pr = _git_noninteractive(["push", "origin", "HEAD"], cwd=wdir)
        if pr.returncode != 0:
            raise RuntimeError(f"Wiki push failed: {pr.stderr.strip() or pr.stdout.strip()}")
    return True, sha, len(changed_lines)


def _generate_sidebar(entries: list[tuple[str, str]]) -> str:
    """Build a compact _Sidebar.md grouped by Home / User / Dev / General."""
    groups: dict[str, list[tuple[str, str]]] = {"User": [], "Dev": [], "General": []}
    has_home = False
    for page, rel_str in sorted(entries, key=lambda x: x[0]):
        if page == "Home":
            has_home = True
            continue
        low = rel_str.lower()
        if low.startswith("user/") or page.lower().startswith("user-"):
            groups["User"].append((page, rel_str))
        elif low.startswith("dev/") or page.lower().startswith("dev-"):
            groups["Dev"].append((page, rel_str))
        else:
            groups["General"].append((page, rel_str))

    lines: list[str] = ["### Navigation", ""]
    if has_home:
        lines.append("- [[Home]]")
    for label in ("User", "Dev", "General"):
        items = groups[label]
        if not items:
            continue
        if label != "General" or groups["User"] or groups["Dev"]:
            lines.append(f"\n**{label}**")
        for page, _ in items:
            display = page.replace("-", " ")
            lines.append(f"- [[{display}|{page}]]")
    return "\n".join(lines).rstrip() + "\n"


def cmd_wiki(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    wiki_url = derive_wiki_url(repo, args.url)

    if args.wiki_cmd == "status":
        proc = _git_noninteractive(["ls-remote", "--heads", wiki_url], cwd=repo)
        if proc.returncode == 0:
            print(f"WIKI: AVAILABLE ({wiki_url})")
        else:
            reason = (proc.stderr.strip() or proc.stdout.strip() or "unreachable").splitlines()[0]
            print(f"WIKI: UNAVAILABLE ({wiki_url})")
            print(f"Reason: {reason}")
        return 0

    if args.wiki_cmd == "pull":
        wdir = _wiki_pull_into_cache(repo, wiki_url)
        print(f"WIKI_DIR: {wdir}")
        return 0

    if args.wiki_cmd == "push":
        wdir = wiki_work_dir(repo)
        if not (wdir / ".git").is_dir():
            raise RuntimeError("Wiki cache not initialized. Run `vf wiki pull` first.")
        changed, sha, count = _wiki_commit_and_push(wdir, args.message, push=not args.no_push)
        if not changed:
            print("WIKI_PUSH: NO_CHANGES")
        else:
            mode = "COMMITTED" if args.no_push else "OK"
            print(f"WIKI_PUSH: {mode} ({sha}, {count} file(s))")
        return 0

    if args.wiki_cmd == "sync":
        cfg = load_config(repo)
        docs_rel = args.dir or cfg.get("docs_dir", "docs")
        docs_path = (repo / docs_rel).resolve()
        if not docs_path.is_dir():
            raise RuntimeError(f"Docs directory not found: {docs_path}")

        md_files = sorted(
            p for p in docs_path.rglob("*.md")
            if p.is_file() and p.name.lower() != "app-context.md"
        )
        if not md_files:
            raise RuntimeError(f"No Markdown files found in {docs_path} to sync.")

        wdir = _wiki_pull_into_cache(repo, wiki_url)

        written_pages: set[str] = set()
        sidebar_entries: list[tuple[str, str]] = []
        for md in md_files:
            rel = md.relative_to(docs_path)
            page = _wiki_page_name(rel)
            target_file = wdir / f"{page}.md"
            target_file.write_text(md.read_text(encoding="utf-8"), encoding="utf-8")
            written_pages.add(target_file.name)
            sidebar_entries.append((page, rel.as_posix()))

        sidebar_file = wdir / "_Sidebar.md"
        sidebar_file.write_text(_generate_sidebar(sidebar_entries), encoding="utf-8")
        written_pages.add("_Sidebar.md")

        # Remove stale top-level .md pages that no longer exist in docs_dir
        for existing in wdir.glob("*.md"):
            if existing.name not in written_pages:
                existing.unlink()

        changed, sha, count = _wiki_commit_and_push(wdir, args.message, push=not args.no_push)
        if not changed:
            print(f"WIKI_SYNC: NO_CHANGES ({len(sidebar_entries)} page(s))")
        else:
            verb = "committed" if args.no_push else "pushed"
            print(f"WIKI_SYNC: OK ({len(sidebar_entries)} page(s), {verb} {sha}, {count} file(s) changed)")
        print(f"WIKI_URL: {wiki_url}")
        return 0

    raise RuntimeError(f"Unknown wiki subcommand: {args.wiki_cmd}")


# ---------------------------------------------------------------------------
# Main CLI entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vf", description="vibe-flow deterministic CLI")
    sub = p.add_subparsers(dest="command", required=True)

    pc = sub.add_parser("config", help="Read .vibe-flow.yml (or AGENTS.md/CLAUDE.md fallback)")
    pc.add_argument("--repo", default=".")
    pc.set_defaults(func=cmd_config)

    ps = sub.add_parser("state", help="Manage per-worktree state in git-dir")
    ps.add_argument("action", choices=["get", "set", "clear"])
    ps.add_argument("--worktree", default=".")
    ps.add_argument("kv", nargs="*")
    ps.set_defaults(func=cmd_state)

    ph = sub.add_parser("hash", help="Compute deterministic worktree hash")
    ph.add_argument("--worktree", default=".")
    ph.set_defaults(func=cmd_hash)

    pg = sub.add_parser("gate", help="Run test + lint and record hash-bound gate.ok")
    pg.add_argument("--worktree", default=".")
    pg.add_argument("--test", default="")
    pg.add_argument("--lint", default=None)
    pg.add_argument("--force", action="store_true")
    pg.add_argument("--serial", action="store_true")
    pg.add_argument("--base", default="")
    pg.add_argument("--max-file-lines", default=None)
    pg.add_argument("--max-lines", type=int, default=20)
    pg.set_defaults(func=cmd_gate)

    psi = sub.add_parser("size", help="Check changed code files against language-aware line limits")
    psi.add_argument("--worktree", default=".")
    psi.add_argument("--base", default="")
    psi.add_argument("--max-file-lines", default=None)
    psi.set_defaults(func=cmd_size)

    pse = sub.add_parser("security", help="Scan diff for secrets, dangerous patterns, security triggers & dep audit")
    pse.add_argument("--worktree", default=".")
    pse.add_argument("--base", default="")
    pse.add_argument("--audit", default=None)
    pse.add_argument("--force-audit", action="store_true")
    pse.set_defaults(func=cmd_security)

    pdu = sub.add_parser("dupes", help="Detect copy-paste code duplication (0-token soft warning)")
    pdu.add_argument("--worktree", default=".")
    pdu.add_argument("--base", default="")
    pdu.add_argument("--min-lines", default=None)
    pdu.set_defaults(func=cmd_dupes)

    psc = sub.add_parser("scope", help="Check changed files against plan")
    psc.add_argument("--worktree", default=".")
    psc.add_argument("--base", default="")
    psc.add_argument("--plan", default="")
    psc.add_argument("--plan-file", default="")
    psc.set_defaults(func=cmd_scope)

    pd = sub.add_parser("diff", help="Filtered git diff for reviewers")
    pd.add_argument("--worktree", default=".")
    pd.add_argument("--base", default="")
    pd.add_argument("--stat", action="store_true")
    pd.set_defaults(func=cmd_diff)

    pco = sub.add_parser("conflicts", help="Detect file overlaps with other active worktrees")
    pco.add_argument("--worktree", default=".")
    pco.add_argument("--base", default="")
    pco.add_argument("--plan", default="")
    pco.add_argument("--plan-file", default="")
    pco.add_argument("--strict", action="store_true")
    pco.set_defaults(func=cmd_conflicts)

    pgr = sub.add_parser("graph", help="Run graphify status/summary/query/path/explain/update using main checkout graph")
    pgr.add_argument("graph_cmd", choices=["status", "summary", "query", "path", "explain", "update"])
    pgr.add_argument("graph_args", nargs=argparse.REMAINDER)
    pgr.add_argument("--worktree", default=".")
    pgr.set_defaults(func=cmd_graph)

    pw = sub.add_parser("wait-checks", help="Poll PR CI checks in one process")
    pw.add_argument("--worktree", default=".")
    pw.add_argument("--forge", default="")
    pw.add_argument("--pr", required=True)
    pw.add_argument("--interval", type=int, default=30)
    pw.add_argument("--timeout", type=int, default=600)
    pw.set_defaults(func=cmd_wait_checks)

    pb = sub.add_parser("board", help="Board operations (GitHub Projects v2 / Forgejo / Gitea)")
    pb.add_argument("board_cmd", choices=["init", "status", "list", "remove"])
    pb.add_argument("--repo", default=".")
    pb.add_argument("--forge", default="")
    pb.add_argument("--project", default="")
    pb.add_argument("--title", default="")
    pb.add_argument("--issue", default="")
    pb.add_argument("--status", default="")
    pb.add_argument("--all", action="store_true")
    pb.set_defaults(func=cmd_board)

    pbf = sub.add_parser("board-facts", help="Collect board & git metrics once for /review")
    pbf.add_argument("--repo", default=".")
    pbf.add_argument("--forge", default="")
    pbf.add_argument("--project", default="")
    pbf.add_argument("--scope", default="all")
    pbf.add_argument("--out-dir", default="")
    pbf.set_defaults(func=cmd_board_facts)

    pdc = sub.add_parser("docs-check", help="Check if commits/diff warrant a doc update & track baseline SHA")
    pdc.add_argument("--repo", default=".")
    pdc.add_argument("--commit", default="", help="Check a specific commit (e.g. merge commit in /done)")
    pdc.add_argument("--since", default="", help="Compare since a specific commit SHA instead of recorded baseline")
    pdc.add_argument("--mark", action="store_true", help="Record HEAD (or --commit) as the last documented commit")
    pdc.set_defaults(func=cmd_docs_check)

    pwk = sub.add_parser("wiki", help="Check, pull, sync, and push the repo's Forge wiki (GitHub/Forgejo/Gitea)")
    pwk.add_argument("wiki_cmd", choices=["status", "pull", "sync", "push"])
    pwk.add_argument("--repo", default=".")
    pwk.add_argument("--url", default="", help="Explicit wiki git URL (defaults to <origin>.wiki.git)")
    pwk.add_argument("--dir", default="", help="Docs directory to sync (for `sync`, defaults to docs_dir or docs)")
    pwk.add_argument("--message", default="docs: sync wiki from repo", help="Commit message for wiki commit")
    pwk.add_argument("--no-push", action="store_true", help="Commit locally in wiki cache without pushing")
    pwk.set_defaults(func=cmd_wiki)

    return p


def main(argv: list[str] | None = None) -> int:
    # Callers read UTF-8; Windows would otherwise write the ANSI code page
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = build_parser()
    args, extra = parser.parse_known_args(argv)
    # argparse (seen on Python 3.11) leaves "state set --worktree <wt> k=v" pairs unparsed
    if args.command == "state" and not any(a.startswith("-") for a in extra):
        args.kv += extra
    elif extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    try:
        return args.func(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
