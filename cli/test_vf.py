#!/usr/bin/env python3
"""Offline unit tests for cli/vf.py (stdlib unittest, zero dependencies)."""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vf  # noqa: E402


def init_git_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True, capture_output=True)
    (path / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, check=True, capture_output=True)


def run_vf(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = vf.main(argv)
    return rc, buf.getvalue()


class TestVfCli(unittest.TestCase):
    def test_config_reads_yml_and_fallbacks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            # Fallback to CLAUDE.md
            (p / "CLAUDE.md").write_text(
                "# Project\n\n## vibe-flow\n\n- Forge: github\n- Board: 4\n- Test: `pytest`\n- Lint: none\n",
                encoding="utf-8",
            )
            cfg = vf.load_config(p)
            self.assertEqual(cfg["forge"], "github")
            self.assertEqual(cfg["board"], "4")
            self.assertEqual(cfg["test"], "pytest")
            self.assertEqual(cfg["lint"], "none")

            # .vibe-flow.yml takes precedence
            (p / ".vibe-flow.yml").write_text(
                "forge: forgejo\nboard: none\ntest: python -m unittest\nlint: ruff check .\nkanban_language: German\ncommit_language: English\n",
                encoding="utf-8",
            )
            cfg2 = vf.load_config(p)
            self.assertEqual(cfg2["forge"], "forgejo")
            self.assertEqual(cfg2["test"], "python -m unittest")
            self.assertEqual(cfg2["kanban_language"], "German")

    def test_state_stored_in_git_dir_keeps_worktree_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            rc, out = run_vf(["state", "set", "--worktree", str(p), "issue=42", "risk=normal", "escalated=false"])
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(data["issue"], 42)
            self.assertEqual(data["risk"], "normal")
            self.assertIs(data["escalated"], False)

            # Working tree must remain completely clean
            status = subprocess.run(
                ["git", "status", "--porcelain"], cwd=p, check=True, text=True, capture_output=True
            ).stdout.strip()
            self.assertEqual(status, "")

            rc, out = run_vf(["state", "get", "--worktree", str(p)])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["issue"], 42)

            rc, out = run_vf(["state", "clear", "--worktree", str(p)])
            self.assertEqual(rc, 0)
            self.assertIn("CLEARED", out)

    def test_gate_green_cached_and_red(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            py = sys.executable

            # Green gate
            rc, out = run_vf(["gate", "--worktree", str(p), "--test", f'"{py}" -c "print(\'3 passed\')"', "--lint", "none"])
            self.assertEqual(rc, 0)
            self.assertIn("GREEN", out)
            self.assertIn("3 passed", out)

            # Cached reuse on identical hash
            rc2, out2 = run_vf(["gate", "--worktree", str(p), "--test", f'"{py}" -c "import sys; sys.exit(1)"', "--lint", "none"])
            self.assertEqual(rc2, 0)
            self.assertIn("Cached: true", out2)

            # Edit invalidates hash -> runs test -> RED
            (p / "README.md").write_text("# Changed\n", encoding="utf-8")
            rc3, out3 = run_vf([
                "gate", "--worktree", str(p),
                "--test", f'"{py}" -c "print(\'FAILED tests/test_a.py::test_x\'); import sys; sys.exit(1)"',
                "--lint", "none",
            ])
            self.assertEqual(rc3, 1)
            self.assertIn("RED", out3)
            self.assertIn("FAILED tests/test_a.py::test_x", out3)

    def test_scope_and_filtered_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            base = vf.git(["rev-parse", "HEAD"], cwd=p)

            (p / "src").mkdir()
            (p / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
            (p / "package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=p, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "changes"], cwd=p, check=True, capture_output=True)

            # Scope detects out-of-scope file
            rc, out = run_vf(["scope", "--worktree", str(p), "--base", base, "--plan", "Update src/app.py"])
            self.assertEqual(rc, 0)
            self.assertIn("OUT OF SCOPE", out)
            self.assertIn("package-lock.json", out)

            # Scope passes when both mentioned
            rc2, out2 = run_vf([
                "scope", "--worktree", str(p), "--base", base,
                "--plan", "Update src/ and package-lock.json",
            ])
            self.assertEqual(rc2, 0)
            self.assertIn("IN SCOPE", out2)

            # Diff excludes lockfile and notes it
            rc3, out3 = run_vf(["diff", "--worktree", str(p), "--base", base])
            self.assertEqual(rc3, 0)
            self.assertIn("Excluded noisy/binary files (1): package-lock.json", out3)
            self.assertIn("src/app.py", out3)
            self.assertNotIn("lockfileVersion", out3)

    def test_analyze_issue_events_and_markdown_export(self) -> None:
        now = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)
        issue = {
            "number": 7,
            "title": "Fix login timeout",
            "state": "OPEN",
            "body": "Goal: fix timeout\nDepends on: #3",
            "labels": [{"name": "bug"}, {"name": "risk/high"}],
            "comments": [
                {"body": "PLAN\nRisk: high", "createdAt": "2026-12-18T10:00:00Z"},
                {"body": "❌ Not ready: gate red", "createdAt": "2026-12-18T12:00:00Z"},
                {"body": "✅ Ready for /done 7", "createdAt": "2026-12-18T15:00:00Z"},
                {"body": "### Feedback from manual check\nButton misaligned", "createdAt": "2026-12-19T09:00:00Z"},
            ],
        }
        row = vf.analyze_issue_events(issue, "Review", {3, 7}, now)
        self.assertEqual(row["type"], "bug")
        self.assertEqual(row["risk"], "high")
        self.assertEqual(row["time_in_progress"], "5h")
        self.assertEqual(row["feedback"], 1)
        self.assertEqual(row["fails"], 1)
        self.assertEqual(row["open_deps"], [3])

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            vf.write_issue_markdown(issue, out_dir)
            md = (out_dir / "7.md").read_text(encoding="utf-8")
            self.assertIn("# #7: Fix login timeout", md)
            self.assertIn("Feedback from manual check", md)

    def test_forge_api_sends_own_user_agent(self) -> None:
        # Proxies such as Cloudflare block the default "Python-urllib" signature
        with mock.patch.dict(os.environ, {"FORGEJO_TOKEN": "dummy"}), mock.patch.object(
            vf.urllib.request, "urlopen"
        ) as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b""
            vf.forge_api("forge.example", "forgejo", "version")
        self.assertEqual(urlopen.call_args.args[0].get_header("User-agent"), "vibe-flow")

    def test_output_is_utf8_on_legacy_console_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            (p / "README.md").write_text("# Gerüst\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-am", "umlaut"], cwd=p, check=True, capture_output=True)
            proc = subprocess.run(
                [sys.executable, vf.__file__, "diff", "--worktree", str(p), "--base", "HEAD~1"],
                env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
                check=True,
                capture_output=True,
            )
            self.assertIn("Gerüst".encode("utf-8"), proc.stdout)

    def test_parse_remote_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            subprocess.run(["git", "remote", "add", "origin", "git@github.com:wuk986/vibe-flow.git"], cwd=p, check=True)
            self.assertEqual(vf.parse_remote_url(p), ("github.com", "wuk986", "vibe-flow"))
            subprocess.run(["git", "remote", "set-url", "origin", "https://codeberg.org/alice/demo.git"], cwd=p, check=True)
            self.assertEqual(vf.parse_remote_url(p), ("codeberg.org", "alice", "demo"))

    def test_conflicts_detects_parallel_worktree_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_repo = root / "repo"
            main_repo.mkdir()
            init_git_repo(main_repo)

            wt1 = root / "wt-1"
            wt2 = root / "wt-2"
            subprocess.run(["git", "worktree", "add", "-b", "1-auth", str(wt1), "main"], cwd=main_repo, check=True, capture_output=True)
            subprocess.run(["git", "worktree", "add", "-b", "2-ui", str(wt2), "main"], cwd=main_repo, check=True, capture_output=True)

            (wt1 / "src").mkdir()
            (wt1 / "src" / "auth.py").write_text("x = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=wt1, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "#1: auth"], cwd=wt1, check=True, capture_output=True)

            # Disjoint plan -> NO CONFLICTS
            rc, out = run_vf(["conflicts", "--worktree", str(wt2), "--base", "main", "--plan", "Edit src/ui.py"])
            self.assertEqual(rc, 0)
            self.assertIn("NO CONFLICTS", out)

            # Overlapping plan -> CONFLICTS
            rc2, out2 = run_vf(["conflicts", "--worktree", str(wt2), "--base", "main", "--plan", "Update src/auth.py", "--strict"])
            self.assertEqual(rc2, 1)
            self.assertIn("CONFLICTS", out2)
            self.assertIn("src/auth.py", out2)
            self.assertIn("1-auth", out2)

    def test_serial_gate_lock_and_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            (p / ".vibe-flow.yml").write_text(
                "forge: github\ncontext: docs/app-context.md\nserial_gate: true\ntest: echo ok\nlint: none\n",
                encoding="utf-8",
            )
            cfg = vf.load_config(p)
            self.assertEqual(cfg["context"], "docs/app-context.md")
            self.assertEqual(cfg["serial_gate"], "true")

            py = sys.executable
            rc, out = run_vf([
                "gate", "--worktree", str(p), "--serial",
                "--test", f'"{py}" -c "print(\'1 passed\')"', "--lint", "none",
            ])
            self.assertEqual(rc, 0)
            self.assertIn("GREEN", out)
            lock_file = vf.get_common_git_dir(p) / "vibe-flow-gate.lock"
            self.assertFalse(lock_file.exists())

    def test_graph_locates_main_checkout_from_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_repo = root / "repo"
            main_repo.mkdir()
            init_git_repo(main_repo)

            wt = root / "wt-graph"
            subprocess.run(["git", "worktree", "add", "-b", "9-graph", str(wt), "main"], cwd=main_repo, check=True, capture_output=True)

            # Before graph exists -> fail-open NO_GRAPH
            self.assertIsNone(vf.find_graph_root(wt))
            rc, out = run_vf(["graph", "--worktree", str(wt), "query", "auth"])
            self.assertEqual(rc, 0)
            self.assertIn("NO_GRAPH", out)

            # Create graphify-out/graph.json ONLY in main checkout (gitignored in real life)
            gdir = main_repo / "graphify-out"
            gdir.mkdir()
            (gdir / "graph.json").write_text('{"nodes": []}\n', encoding="utf-8")

            # From worktree, find_graph_root must locate main checkout
            self.assertEqual(vf.find_graph_root(wt), main_repo.resolve())
            rc2, out2 = run_vf(["graph", "--worktree", str(wt), "status"])
            self.assertEqual(rc2, 0)
            self.assertIn("graph.json", out2)

    def test_file_size_language_defaults_soft_warn_and_ratchet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            # Pre-existing oversized Python file (450 lines > 400 default)
            (p / "legacy.py").write_text("\n".join(f"x{i} = {i}" for i in range(450)) + "\n", encoding="utf-8")
            subprocess.run(["git", "add", "legacy.py"], cwd=p, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add legacy"], cwd=p, check=True, capture_output=True)
            base = vf.git(["rev-parse", "HEAD"], cwd=p)

            # 1. Test file with 600 lines is ignored -> GREEN
            (p / "tests").mkdir()
            (p / "tests" / "test_big.py").write_text("\n".join(f"y{i} = {i}" for i in range(600)) + "\n", encoding="utf-8")
            # 2. New 350-line C# file (<= 500) -> GREEN
            (p / "Service.cs").write_text("\n".join(f"// line {i}" for i in range(350)) + "\n", encoding="utf-8")
            # 3. New 250-line TSX file (>= 80% of 300) -> GREEN with soft warning
            (p / "App.tsx").write_text("\n".join(f"// line {i}" for i in range(250)) + "\n", encoding="utf-8")
            # 4. Grandfathered legacy.py edited without growing (448 lines) -> GREEN
            (p / "legacy.py").write_text("\n".join(f"x{i} = {i}" for i in range(448)) + "\n", encoding="utf-8")

            rc, out = run_vf(["size", "--worktree", str(p), "--base", base])
            self.assertEqual(rc, 0)
            self.assertIn("GREEN", out)
            self.assertIn("App.tsx: 250/300 lines", out)

            # 5. New TSX file exceeding 300 lines -> RED
            (p / "Big.tsx").write_text("\n".join(f"// line {i}" for i in range(310)) + "\n", encoding="utf-8")
            rc2, out2 = run_vf(["size", "--worktree", str(p), "--base", base])
            self.assertEqual(rc2, 1)
            self.assertIn("RED", out2)
            self.assertIn("Big.tsx: 310 lines (limit 300", out2)

            # 6. Grandfathered legacy.py grows (455 > 450) -> RED
            (p / "Big.tsx").unlink()
            (p / "legacy.py").write_text("\n".join(f"x{i} = {i}" for i in range(455)) + "\n", encoding="utf-8")
            rc3, out3 = run_vf(["size", "--worktree", str(p), "--base", base])
            self.assertEqual(rc3, 1)
            self.assertIn("grandfathered files must not grow", out3)

            # 7. Override via .vibe-flow.yml (max_file_lines: none) -> GREEN
            (p / ".vibe-flow.yml").write_text("max_file_lines: none\n", encoding="utf-8")
            rc4, out4 = run_vf(["size", "--worktree", str(p), "--base", base])
            self.assertEqual(rc4, 0)
            self.assertIn("GREEN", out4)

    def test_security_secrets_patterns_and_manifest_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            base = vf.git(["rev-parse", "HEAD"], cwd=p)

            # 1. .env.example with placeholder is allowed -> GREEN
            (p / ".env.example").write_text('API_KEY="your_example_key_here"\n', encoding="utf-8")
            # 2. Dangerous code pattern produces soft warning (still GREEN)
            (p / "runner.py").write_text("import subprocess\nsubprocess.run('ls', shell=True)\n", encoding="utf-8")
            rc, out = run_vf(["security", "--worktree", str(p), "--base", base])
            self.assertEqual(rc, 0)
            self.assertIn("GREEN", out)
            self.assertIn("shell-injection-risk", out)

            # 3. Leaked AWS key -> RED (and secret value must NOT be echoed)
            fake_aws = "AKIA" + "1234567890ABCDEF"
            (p / "leak.py").write_text(f'AWS_KEY = "{fake_aws}"\n', encoding="utf-8")
            rc2, out2 = run_vf(["security", "--worktree", str(p), "--base", base])
            self.assertEqual(rc2, 1)
            self.assertIn("RED", out2)
            self.assertIn("aws-access-key", out2)
            self.assertNotIn(fake_aws, out2)

            # 4. Forbidden .env file -> RED
            (p / "leak.py").unlink()
            (p / ".env").write_text("FOO=bar\n", encoding="utf-8")
            rc3, out3 = run_vf(["security", "--worktree", str(p), "--base", base])
            self.assertEqual(rc3, 1)
            self.assertIn("forbidden secret/env file", out3)

            # 5. Manifest change triggers security_audit command
            (p / ".env").unlink()
            (p / "package.json").write_text('{"name": "demo"}\n', encoding="utf-8")
            py = sys.executable
            rc4, out4 = run_vf([
                "security", "--worktree", str(p), "--base", base,
                "--audit", f'"{py}" -c "print(\'2 high vulnerabilities\'); import sys; sys.exit(1)"',
            ])
            self.assertEqual(rc4, 1)
            self.assertIn("security_audit failed", out4)
            self.assertIn("Security-Review: REQUIRED", out4)

    def test_security_review_trigger_paths_and_quiet_normal_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            base = vf.git(["rev-parse", "HEAD"], cwd=p)

            # Normal helper file -> no Security-Review trigger
            (p / "src").mkdir()
            (p / "src" / "format_date.py").write_text("def fmt(d):\n    return str(d)\n", encoding="utf-8")
            rc, out = run_vf(["security", "--worktree", str(p), "--base", base])
            self.assertEqual(rc, 0)
            self.assertNotIn("Security-Review: REQUIRED", out)

            # Sensitive path -> triggers Security-Review: REQUIRED
            (p / "src" / "auth_guard.py").write_text("def check(user):\n    return bool(user)\n", encoding="utf-8")
            rc2, out2 = run_vf(["security", "--worktree", str(p), "--base", base])
            self.assertEqual(rc2, 0)
            self.assertIn("Security-Review: REQUIRED", out2)
            self.assertIn("src/auth_guard.py", out2)

            # Custom security_paths in .vibe-flow.yml
            (p / "src" / "auth_guard.py").unlink()
            (p / ".vibe-flow.yml").write_text("security_paths: vault, kms\n", encoding="utf-8")
            (p / "src" / "kms_client.py").write_text("def sign(x):\n    return x\n", encoding="utf-8")
            rc3, out3 = run_vf(["security", "--worktree", str(p), "--base", base])
            self.assertEqual(rc3, 0)
            self.assertIn("Security-Review: REQUIRED", out3)
            self.assertIn("src/kms_client.py", out3)

    def test_dupes_detects_cross_and_intra_file_clones_and_respects_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            block = "\n".join([
                "def process_order(order):",
                "    subtotal = sum(i.price * i.qty for i in order.items)",
                "    discount = subtotal * 0.1 if subtotal > 100 else 0",
                "    taxable = subtotal - discount",
                "    tax = round(taxable * 0.2, 2)",
                "    shipping = 0 if taxable > 50 else 5.99",
                "    total = round(taxable + tax + shipping, 2)",
                "    return {'subtotal': subtotal, 'tax': tax, 'total': total}",
            ]) + "\n"
            (p / "src").mkdir()
            (p / "src" / "orders.py").write_text(block, encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=p, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "add orders"], cwd=p, check=True, capture_output=True)
            base = vf.git(["rev-parse", "HEAD"], cwd=p)

            # Copy-paste into another file (with extra comments/whitespace) -> detected as soft warning
            (p / "src" / "invoices.py").write_text("# copied logic\n\n" + block, encoding="utf-8")
            # Copy-paste in tests/ must be ignored
            (p / "tests").mkdir()
            (p / "tests" / "test_orders.py").write_text(block, encoding="utf-8")

            rc, out = run_vf(["dupes", "--worktree", str(p), "--base", base])
            self.assertEqual(rc, 0)
            self.assertIn("GREEN", out)
            self.assertIn("src/invoices.py", out)
            self.assertIn("src/orders.py", out)
            self.assertNotIn("test_orders.py", out)

            # Intra-file duplicate
            (p / "src" / "invoices.py").unlink()
            (p / "src" / "dup_local.py").write_text(block + "\n# second copy\n" + block, encoding="utf-8")
            rc2, out2 = run_vf(["dupes", "--worktree", str(p), "--base", base])
            self.assertEqual(rc2, 0)
            self.assertIn("src/dup_local.py", out2)

            # Disabled via .vibe-flow.yml -> no warnings
            (p / ".vibe-flow.yml").write_text("dupe_min_lines: none\n", encoding="utf-8")
            rc3, out3 = run_vf(["dupes", "--worktree", str(p), "--base", base])
            self.assertEqual(rc3, 0)
            self.assertNotIn("Warnings:", out3)

    def test_docs_check_and_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            (p / ".vibe-flow.yml").write_text(
                "forge: github\n"
                "docs_mode: split\n"
                "docs_dir: docs\n"
                "docs_wiki: auto\n"
                "docs_wiki_target: AI\n"
                "docs_language: German\n",
                encoding="utf-8",
            )
            rc_cfg, out_cfg = run_vf(["config", "--repo", str(p)])
            self.assertEqual(rc_cfg, 0)
            cfg = json.loads(out_cfg)
            self.assertEqual(cfg["docs_mode"], "split")
            self.assertEqual(cfg["docs_wiki_target"], "AI")
            self.assertEqual(cfg["docs_language"], "German")
            subprocess.run(["git", "add", ".vibe-flow.yml"], cwd=p, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: add vibe-flow config"], cwd=p, check=True, capture_output=True)

            # Without baseline -> recommends initial doc baseline
            rc0, out0 = run_vf(["docs-check", "--repo", str(p)])
            self.assertEqual(rc0, 0)
            self.assertIn("Last-Documented: none", out0)
            self.assertIn("Docs-Update: RECOMMENDED", out0)

            # Mark baseline -> clean NONE
            rc_mark, out_mark = run_vf(["docs-check", "--repo", str(p), "--mark"])
            self.assertEqual(rc_mark, 0)
            self.assertIn("DOCS_MARKED:", out_mark)
            rc1, out1 = run_vf(["docs-check", "--repo", str(p)])
            self.assertEqual(rc1, 0)
            self.assertIn("Docs-Update: NONE", out1)

            # Internal test-only bugfix -> NONE
            (p / "tests").mkdir()
            (p / "tests" / "test_helper.py").write_text("assert True\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=p, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "fix: internal test tweak"], cwd=p, check=True, capture_output=True)
            rc2, out2 = run_vf(["docs-check", "--repo", str(p), "--commit", "HEAD"])
            self.assertEqual(rc2, 0)
            self.assertIn("Docs-Update: NONE", out2)

            # Feature + CLI file change -> RECOMMENDED
            (p / "cli").mkdir()
            (p / "cli" / "export.py").write_text("def run():\n    return 0\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=p, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: add export command"], cwd=p, check=True, capture_output=True)
            rc3, out3 = run_vf(["docs-check", "--repo", str(p), "--commit", "HEAD"])
            self.assertEqual(rc3, 0)
            self.assertIn("Docs-Update: RECOMMENDED", out3)
            self.assertIn("new feature commit", out3)
            self.assertIn("public interface / UI / CLI change", out3)
            self.assertIn("cli/export.py", out3)

            # Incremental check since marked baseline also detects it
            rc4, out4 = run_vf(["docs-check", "--repo", str(p)])
            self.assertEqual(rc4, 0)
            self.assertIn("Docs-Update: RECOMMENDED", out4)

    def test_installer_multi_harness_resolution_and_links(self) -> None:
        adapters_dir = Path(__file__).resolve().parent.parent / "adapters"
        sys.path.insert(0, str(adapters_dir))
        try:
            import install as installer  # type: ignore
        finally:
            sys.path.pop(0)

        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            (fake_home / ".claude").mkdir(parents=True)
            (fake_home / ".gemini" / "config").mkdir(parents=True)

            auto_targets = installer.resolve_targets("user", "auto", home=fake_home)
            auto_names = [t["name"] for t in auto_targets]
            self.assertEqual(auto_names, ["agents", "claude", "antigravity"])
            agy = [t for t in auto_targets if t["name"] == "antigravity"][0]
            self.assertEqual(agy["kind"], "plugin")
            self.assertTrue(str(agy["dest"]).endswith(os.path.join("plugins", "vibe-flow")))
            self.assertTrue((installer.repo_root() / "plugin.json").is_file())

            all_targets = installer.resolve_targets("user", "all", home=fake_home)
            self.assertEqual(
                [t["name"] for t in all_targets],
                ["agents", "claude", "antigravity", "codex", "opencode", "cursor"],
            )

            proj_dir = Path(tmp) / "project"
            proj_dir.mkdir()
            proj_targets = installer.resolve_targets("project", "auto", project_dir=proj_dir)
            self.assertEqual([t["name"] for t in proj_targets], ["agents", "claude"])

            selected = installer.resolve_targets("user", "claude,antigravity", home=fake_home)
            self.assertEqual([t["name"] for t in selected], ["claude", "antigravity"])

            with self.assertRaises(ValueError):
                installer.resolve_targets("user", "nonexistent", home=fake_home)

            # Dry-run CLI invocation succeeds cleanly
            rc_dry = installer.main(["--scope", "project", "--dry-run"])
            self.assertEqual(rc_dry, 0)

    def test_wiki_url_mapping_sidebar_and_sync(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "app"
            repo.mkdir()
            init_git_repo(repo)
            subprocess.run(
                ["git", "remote", "add", "origin", "https://github.com/acme/demo.git"],
                cwd=repo,
                check=True,
                capture_output=True,
            )

            # URL derivation (GitHub, SSH, Forgejo/Gitea, explicit override)
            self.assertEqual(vf.derive_wiki_url(repo), "https://github.com/acme/demo.wiki.git")
            self.assertEqual(
                vf.derive_wiki_url(repo, "git@git.example.com:team/app.wiki.git"),
                "git@git.example.com:team/app.wiki.git",
            )

            # Page name & sidebar mapping
            self.assertEqual(vf._wiki_page_name(Path("README.md")), "Home")
            self.assertEqual(vf._wiki_page_name(Path("dev/setup.md")), "Dev-Setup")
            self.assertEqual(vf._wiki_page_name(Path("user/quick-start.md")), "User-Quick-Start")

            sidebar = vf._generate_sidebar(
                [("Home", "README.md"), ("Dev-Setup", "dev/setup.md"), ("User-Quick-Start", "user/quick-start.md")]
            )
            self.assertIn("- [[Home]]", sidebar)
            self.assertIn("**User**", sidebar)
            self.assertIn("**Dev**", sidebar)
            self.assertIn("[[Dev Setup|Dev-Setup]]", sidebar)

            # Prepare repo docs/ (including internal app-context.md which must be excluded)
            (repo / "docs" / "dev").mkdir(parents=True)
            (repo / "docs" / "user").mkdir(parents=True)
            (repo / "docs" / "README.md").write_text("# App Docs\n", encoding="utf-8")
            (repo / "docs" / "dev" / "setup.md").write_text("# Dev Setup\n", encoding="utf-8")
            (repo / "docs" / "user" / "quickstart.md").write_text("# Quickstart\n", encoding="utf-8")
            (repo / "docs" / "app-context.md").write_text("# Internal Context\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "docs: add docs"], cwd=repo, check=True, capture_output=True)

            # Prepare local wiki cache inside git-dir (with one stale page to verify cleanup)
            wdir = vf.wiki_work_dir(repo)
            wdir.mkdir(parents=True)
            init_git_repo(wdir)
            (wdir / "Stale-Page.md").write_text("# Old\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=wdir, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "old page"], cwd=wdir, check=True, capture_output=True)

            with mock.patch.object(vf, "_wiki_pull_into_cache", return_value=wdir):
                rc_sy, out_sy = run_vf(["wiki", "sync", "--repo", str(repo), "--dir", "docs", "--no-push"])
                self.assertEqual(rc_sy, 0)
                self.assertIn("WIKI_SYNC: OK (3 page(s), committed", out_sy)

                self.assertTrue((wdir / "Home.md").is_file())
                self.assertTrue((wdir / "Dev-Setup.md").is_file())
                self.assertTrue((wdir / "User-Quickstart.md").is_file())
                self.assertTrue((wdir / "_Sidebar.md").is_file())
                self.assertFalse((wdir / "App-Context.md").exists())
                self.assertFalse((wdir / "Stale-Page.md").exists())

                # Second sync with no changes -> NO_CHANGES
                rc_sy2, out_sy2 = run_vf(["wiki", "sync", "--repo", str(repo), "--dir", "docs", "--no-push"])
                self.assertEqual(rc_sy2, 0)
                self.assertIn("WIKI_SYNC: NO_CHANGES", out_sy2)

            # Direct wiki edit + push (--no-push)
            (wdir / "FAQ.md").write_text("# FAQ\n", encoding="utf-8")
            rc_ps, out_ps = run_vf(["wiki", "push", "--repo", str(repo), "--message", "docs: add FAQ", "--no-push"])
            self.assertEqual(rc_ps, 0)
            self.assertIn("WIKI_PUSH: COMMITTED", out_ps)

            # Main repo working tree stays 100% clean
            self.assertEqual(vf.git(["status", "--porcelain"], cwd=repo), "")

    def test_graph_json_fallback_summary_query_and_config_modes(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            init_git_repo(p)
            gdir = p / "graphify-out"
            gdir.mkdir()
            graph_data = {
                "nodes": [
                    {"id": "n1", "label": "AuthService", "source_file": "src/auth/service.py"},
                    {"id": "n2", "label": "TokenStore", "source_file": "src/auth/tokens.py"},
                    {"id": "n3", "label": "InvoiceController", "source_file": "src/billing/invoice.py"},
                ],
                "links": [
                    {"source": "n1", "target": "n2"},
                    {"source": "n3", "target": "n1"},
                ],
            }
            (gdir / "graph.json").write_text(json.dumps(graph_data), encoding="utf-8")

            # Even without graphify CLI installed, status/summary/query work via JSON fallback
            with mock.patch.object(vf, "find_graphify_bin", return_value=None):
                rc_st, out_st = run_vf(["graph", "status", "--worktree", str(p)])
                self.assertEqual(rc_st, 0)
                self.assertIn("AVAILABLE:", out_st)
                self.assertIn("3 nodes, 2 edges", out_st)
                self.assertIn("runner=json-fallback", out_st)

                rc_sm, out_sm = run_vf(["graph", "summary", "--worktree", str(p)])
                self.assertEqual(rc_sm, 0)
                self.assertIn("GRAPH_SUMMARY: 3 nodes, 2 edges", out_sm)
                self.assertIn("AuthService", out_sm)

                rc_q, out_q = run_vf(["graph", "query", "--worktree", str(p), "auth"])
                self.assertEqual(rc_q, 0)
                self.assertIn("AuthService", out_q)
                self.assertIn("TokenStore", out_q)

            # graphify: off disables lookups cleanly
            (p / ".vibe-flow.yml").write_text("graphify: off\n", encoding="utf-8")
            rc_off, out_off = run_vf(["graph", "status", "--worktree", str(p)])
            self.assertEqual(rc_off, 0)
            self.assertIn("OFF:", out_off)

            # graphify: required returns exit 1 when graph.json is missing
            (gdir / "graph.json").unlink()
            (p / ".vibe-flow.yml").write_text("graphify: required\n", encoding="utf-8")
            rc_req, out_req = run_vf(["graph", "status", "--worktree", str(p)])
            self.assertEqual(rc_req, 1)
            self.assertIn("MISSING:", out_req)


if __name__ == "__main__":
    unittest.main()
