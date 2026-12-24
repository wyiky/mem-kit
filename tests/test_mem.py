#!/usr/bin/env python3
"""Comprehensive isolated unit & integration tests for mem-kit v2.0.0.

Uses Python 3.8+ standard library unittest only.
Every test runs in its own tempfile.TemporaryDirectory() with HOME,
MEM_CONFIG_DIR, MEM_ALIASES, and MEM_LANG overridden so the real user
environment is never read or modified.
"""
import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEM_BIN = os.path.join(REPO_ROOT, "mem")
HAS_RG = shutil.which("rg") is not None


class MemTestCase(unittest.TestCase):
    """Base test case providing a fully isolated temporary HOME and mem runner."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mem-kit-test-")
        # Resolve symlinks (e.g. /var -> /private/var on macOS) so display_path matches realpath
        self.root = os.path.realpath(self._tmp.name)
        self.home = os.path.join(self.root, "home")
        self.conf_dir = os.path.join(self.home, ".config", "mem")
        self.conf_path = os.path.join(self.conf_dir, "config.json")
        self.aliases_path = os.path.join(self.conf_dir, "aliases.tsv")
        os.makedirs(self.conf_dir, exist_ok=True)

    def tearDown(self):
        self._tmp.cleanup()

    def make_env(self, lang="en", extra=None):
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": self.home,
            "MEM_CONFIG_DIR": self.conf_dir,
            "MEM_ALIASES": self.aliases_path,
            "MEM_LANG": lang,
            "LC_ALL": "C.UTF-8" if lang == "en" else "zh_CN.UTF-8",
            "LANG": "C.UTF-8" if lang == "en" else "zh_CN.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        if extra:
            env.update(extra)
        return env

    def run_mem(self, *args, lang="en", env_extra=None, cwd=None):
        cmd = [sys.executable, MEM_BIN] + list(args)
        return subprocess.run(
            cmd,
            cwd=cwd or self.home,
            env=self.make_env(lang=lang, extra=env_extra),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def run_mem_json(self, *args, expected_rc=0, lang="en"):
        proc = self.run_mem(*args, lang=lang)
        self.assertEqual(
            proc.returncode,
            expected_rc,
            "Command {} exited {} (expected {}).\nSTDOUT:\n{}\nSTDERR:\n{}".format(
                args, proc.returncode, expected_rc, proc.stdout, proc.stderr
            ),
        )
        try:
            data = json.loads(proc.stdout)
        except ValueError as exc:
            self.fail(
                "Command {} did not output pure valid JSON: {}\nSTDOUT:\n{}\nSTDERR:\n{}".format(
                    args, exc, proc.stdout, proc.stderr
                )
            )
        return data, proc

    def write_text(self, path, content, mtime=None):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def write_bytes(self, path, raw, mtime=None):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(raw)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def write_conf(self, data):
        self.write_text(self.conf_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    def write_aliases(self, lines):
        self.write_text(self.aliases_path, "\n".join(lines) + "\n")

    def snapshot_tree(self, base_dir):
        """Return deterministic map of all files/dirs under base_dir for read-only verification."""
        snap = {}
        for cur, dirs, files in os.walk(base_dir):
            dirs.sort()
            files.sort()
            rel_cur = os.path.relpath(cur, base_dir)
            snap[("dir", rel_cur)] = None
            for fn in files:
                full = os.path.join(cur, fn)
                rel = os.path.relpath(full, base_dir)
                st = os.lstat(full)
                if os.path.islink(full):
                    snap[("link", rel)] = os.readlink(full)
                else:
                    with open(full, "rb") as fh:
                        digest = hashlib.sha256(fh.read()).hexdigest()
                    snap[("file", rel)] = (st.st_size, int(st.st_mtime_ns), digest)
        return snap

    def collect_hit_set(self, search_data):
        hits = set()
        for layer in search_data["layers"]:
            for h in layer["hits"]:
                hits.add((layer["layer"], h["path"], h["section_start"]))
        return hits

    def all_hits(self, search_data):
        out = []
        for layer in search_data["layers"]:
            out.extend(layer["hits"])
        return out


class TestCompatibilityAndCLI(MemTestCase):
    """Requirement 1 & 14: Python 3.8 AST compatibility and CLI edge cases."""

    def test_python38_ast_compatibility(self):
        with open(MEM_BIN, "r", encoding="utf-8") as fh:
            source = fh.read()
        tree = ast.parse(source, filename=MEM_BIN, feature_version=(3, 8))
        self.assertIsInstance(tree, ast.Module)

    def test_version_flag(self):
        proc = self.run_mem("--version")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "mem 2.0.0")

    def test_search_option_before_positional(self):
        codex_dir = os.path.join(self.home, ".codex", "memories")
        self.write_text(os.path.join(codex_dir, "MEMORY.md"), "# Index\nnormal entry\n")
        self.write_text(os.path.join(codex_dir, "raw_memories.md"), "# Raw\nRAW_ONLY_KEYWORD_XYZ\n")
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["codex"],
                "stores": {"codex": {"agent": "codex", "path": codex_dir}},
            }
        )

        # Option before positional word must work
        proc = self.run_mem("search", "--raw", "RAW_ONLY_KEYWORD_XYZ")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("raw_memories.md", proc.stdout)

        data, _ = self.run_mem_json("search", "--json", "--raw", "RAW_ONLY_KEYWORD_XYZ")
        self.assertEqual(data["total_hits"], 1)
        self.assertEqual(self.all_hits(data)[0]["layer"], "L3")

        # Also test --agent before positional word
        data_agent, _ = self.run_mem_json("search", "--agent", "codex", "--json", "normal")
        self.assertEqual(data_agent["total_hits"], 1)
        self.assertEqual(data_agent["only_agents"], ["codex"])

    def test_json_outputs_are_pure_valid_json(self):
        claude_dir = os.path.join(self.home, ".claude", "projects", "app", "memory")
        note = self.write_text(os.path.join(claude_dir, "note.md"), "# Note\nhello json world\n")
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:app": {"agent": "claude", "path": claude_dir}},
            }
        )

        map_data, _ = self.run_mem_json("map", "--json")
        self.assertEqual(map_data["version"], "2.0.0")

        search_data, _ = self.run_mem_json("search", "hello", "--json")
        self.assertEqual(search_data["total_hits"], 1)

        show_data, _ = self.run_mem_json("show", note, "--json")
        self.assertTrue(show_data["ok"])
        self.assertIn("hello json world", show_data["content"])

        recent_data, _ = self.run_mem_json("recent", "--days", "7", "--json")
        self.assertEqual(recent_data["total"], 1)

        doc_data, _ = self.run_mem_json("doctor", "--json")
        self.assertEqual(doc_data["version"], "2.0.0")

    def test_zh_locale_runs_cleanly(self):
        claude_dir = os.path.join(self.home, ".claude", "projects", "zh", "memory")
        self.write_text(os.path.join(claude_dir, "memo.md"), "# 中文记忆\n测试双语输出\n")
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:zh": {"agent": "claude", "path": claude_dir}},
            }
        )
        proc = self.run_mem("search", "双语", lang="zh")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("查询:", proc.stdout)
        self.assertIn("memo.md", proc.stdout)


class TestSearchLiteralChineseAndDifferential(MemTestCase):
    """Requirements 2, 3, 4: Literal/symbol search, Chinese search, rg vs python differential."""

    def setUp(self):
        super().setUp()
        self.claude_dir = os.path.join(self.home, ".claude", "projects", "proj", "memory")
        self.codex_dir = os.path.join(self.home, ".codex", "memories")
        now = time.time()

        # Symbols & literals file
        self.sym_file = self.write_text(
            os.path.join(self.claude_dir, "symbols.md"),
            "\n".join(
                [
                    "# Symbols and Literals",
                    "Repo name is mem-kit for cross-agent memory.",
                    "Hosted on github.com/example/mem-kit.",
                    "Server IP: 192.168.50.3 on LAN.",
                    "Compiled with C++ and C# toolchains.",
                    "CLI flag example: use --agent codex to narrow scope.",
                    'Quoted phrase: "exact match with spaces" and \'single quotes\'.',
                    "Platforms supported: macOS/Linux and Windows.",
                    "Protocol prefix: https://example.org/docs",
                    "",
                ]
            ),
            mtime=now - 60,
        )

        # Decoy file to prove regex metacharacters are NOT expanded
        self.decoy_file = self.write_text(
            os.path.join(self.claude_dir, "decoy.md"),
            "\n".join(
                [
                    "# Regex Decoy",
                    "Not a real IP: 192X168Y50Z3",
                    "Not real domain: githubXcom",
                    "Single letter C without plus signs",
                    "",
                ]
            ),
            mtime=now - 120,
        )

        # Chinese & mixed file
        self.zh_file = self.write_text(
            os.path.join(self.claude_dir, "chinese.md"),
            "\n".join(
                [
                    "# 中文与中英混合记录",
                    "单字测试：锚点位于本地磁盘。",
                    "双字测试：灰度部署流程已经验证。",
                    "多字测试：跨工具共享记忆无需后台服务。",
                    "中英混合：千川ROI复盘以及部署Redis集群注意事项。",
                    "",
                ]
            ),
            mtime=now - 180,
        )

        # Codex multi-layer files
        self.write_text(
            os.path.join(self.codex_dir, "MEMORY.md"),
            "# Codex L0\nSummary mentions mem-kit and 灰度部署.\n",
            mtime=now - 30,
        )
        self.write_text(
            os.path.join(self.codex_dir, "rollout_summaries", "2026-12-20.md"),
            "# Rollout\nSession touched github.com and C++.\n",
            mtime=now - 90,
        )
        self.write_text(
            os.path.join(self.codex_dir, "raw_memories.md"),
            "# Raw L3\nContains 192.168.50.3 and 锚.\n",
            mtime=now - 100,
        )
        self.write_text(
            os.path.join(self.codex_dir, "extensions", "MEMORY.md"),
            "# Ext L4\nEvidence has macOS/Linux and https:.\n",
            mtime=now - 110,
        )

        self.write_aliases(
            [
                "deploy\t灰度部署|rollout",
                "redis\t缓存集群",
            ]
        )

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude", "codex"],
                "stores": {
                    "claude:proj": {"agent": "claude", "path": self.claude_dir},
                    "codex": {"agent": "codex", "path": self.codex_dir},
                },
            }
        )

    def test_literal_and_symbol_queries(self):
        cases = [
            (["mem-kit"], "symbols.md"),
            (["github.com"], "symbols.md"),
            (["192.168.50.3"], "symbols.md"),
            (["C++"], "symbols.md"),
            (["C#"], "symbols.md"),
            (["--", "--agent"], "symbols.md"),
            (['"exact match with spaces"'], "symbols.md"),
            (["exact match with spaces"], "symbols.md"),
            (["macOS/Linux"], "symbols.md"),
            (["https:"], "symbols.md"),
        ]
        for query_args, expected_basename in cases:
            for backend in ("python", "rg") if HAS_RG else ("python",):
                data, _ = self.run_mem_json(
                    "search", "--backend", backend, "--json", *query_args
                )
                hit_paths = [h["path"] for h in self.all_hits(data)]
                self.assertTrue(
                    any(p.endswith(expected_basename) for p in hit_paths),
                    "Expected {} for query {} (backend={}), got {}".format(
                        expected_basename, query_args, backend, hit_paths
                    ),
                )
                # Decoy file must NEVER match literal dots / pluses
                self.assertFalse(
                    any(p.endswith("decoy.md") for p in hit_paths),
                    "Decoy matched literal query {} (backend={})".format(query_args, backend),
                )

    def test_chinese_and_mixed_queries(self):
        queries = [
            "锚",                 # single char
            "灰度",               # two-char
            "跨工具共享记忆",     # multi-char
            "部署Redis集群",      # mixed Chinese+English
            "千川ROI复盘",        # mixed Chinese+English
        ]
        for q in queries:
            data, _ = self.run_mem_json("search", "--backend", "python", "--json", q)
            hit_paths = [h["path"] for h in self.all_hits(data)]
            self.assertTrue(
                any(p.endswith("chinese.md") for p in hit_paths),
                "Chinese query {!r} did not hit chinese.md; got {}".format(q, hit_paths),
            )

    @unittest.skipUnless(HAS_RG, "ripgrep (rg) is not installed")
    def test_differential_rg_vs_python(self):
        battery = [
            ["mem-kit"],
            ["github.com"],
            ["192.168.50.3"],
            ["C++"],
            ["C#"],
            ["--", "--agent"],
            ['"exact match with spaces"'],
            ["macOS/Linux"],
            ["https:"],
            ["锚"],
            ["灰度"],
            ["跨工具共享记忆"],
            ["部署Redis集群"],
            ["deploy"],
            ["mem-kit", "github.com"],
            ["--and", "mem-kit", "github.com"],
            ["--raw", "192.168.50.3"],
            ["--deep", "macOS/Linux"],
            ["--raw", "--deep", "https:"],
            ["--agent", "codex", "github.com"],
            ["--since", "1", "mem-kit"],
            ["NON_EXISTENT_TERM_99999"],
        ]
        for query_args in battery:
            rg_data, _ = self.run_mem_json("search", "--backend", "rg", "--json", *query_args)
            py_data, _ = self.run_mem_json("search", "--backend", "python", "--json", *query_args)

            rg_set = self.collect_hit_set(rg_data)
            py_set = self.collect_hit_set(py_data)
            self.assertEqual(
                rg_set,
                py_set,
                "Backend mismatch for query {}.\nrg: {}\npy: {}".format(query_args, rg_set, py_set),
            )
            self.assertEqual(rg_data["total_hits"], py_data["total_hits"])
            self.assertIn("rg", rg_data["backend"])
            self.assertEqual(py_data["backend"], "python")


class TestAliasRankingAndFilters(MemTestCase):
    """Requirement 5: Grouped alias expansion, full-coverage ranking, --and, --since."""

    def setUp(self):
        super().setUp()
        self.store = os.path.join(self.home, ".claude", "projects", "rank", "memory")
        now = time.time()
        self.write_aliases(
            [
                "deploy\trelease|rollout|发布",
                "cache\tredis|缓存",
            ]
        )

        # File A matches THREE aliases of group 1 only, newer & lots of hits
        self.file_partial = self.write_text(
            os.path.join(self.store, "partial.md"),
            "\n".join(
                [
                    "# deploy release rollout 发布",
                    "Line 1: deploy happened.",
                    "Line 2: release notes.",
                    "Line 3: rollout succeeded.",
                    "Line 4: 发布完成。",
                    "",
                ]
            ),
            mtime=now - 10,
        )

        # File B matches ONE alias of group 1 and ONE alias of group 2 (older)
        self.file_full = self.write_text(
            os.path.join(self.store, "full.md"),
            "\n".join(
                [
                    "# Notes",
                    "Today we did a 发布 and warmed redis.",
                    "",
                ]
            ),
            mtime=now - 86400 * 3,
        )

        # File C is 30 days old, matches both groups
        self.file_old = self.write_text(
            os.path.join(self.store, "old.md"),
            "# Old\ndeploy with cache long ago.\n",
            mtime=now - 86400 * 30,
        )

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:rank": {"agent": "claude", "path": self.store}},
            }
        )

    def test_grouped_alias_accounting_and_ranking(self):
        data, _ = self.run_mem_json("search", "deploy", "cache", "--json")
        hits = self.all_hits(data)
        by_name = {os.path.basename(h["path"]): h for h in hits}

        self.assertIn("partial.md", by_name)
        self.assertIn("full.md", by_name)
        # Matching multiple aliases of group 1 MUST still count as covered_groups == 1
        self.assertEqual(by_name["partial.md"]["covered_groups"], 1)
        self.assertEqual(by_name["partial.md"]["total_groups"], 2)
        self.assertFalse(by_name["partial.md"]["full_coverage"])

        self.assertEqual(by_name["full.md"]["covered_groups"], 2)
        self.assertEqual(by_name["full.md"]["total_groups"], 2)
        self.assertTrue(by_name["full.md"]["full_coverage"])

        # Full-coverage [2/2] MUST rank above partial [1/2]
        order = [os.path.basename(h["path"]) for h in hits]
        self.assertLess(order.index("full.md"), order.index("partial.md"))
        self.assertLess(order.index("old.md"), order.index("partial.md"))

    def test_strict_and_and_since_filters(self):
        data_and, _ = self.run_mem_json("search", "--and", "deploy", "cache", "--json")
        names_and = [os.path.basename(h["path"]) for h in self.all_hits(data_and)]
        self.assertIn("full.md", names_and)
        self.assertIn("old.md", names_and)
        self.assertNotIn("partial.md", names_and)

        data_since, _ = self.run_mem_json("search", "--since", "7", "deploy", "cache", "--json")
        names_since = [os.path.basename(h["path"]) for h in self.all_hits(data_since)]
        self.assertIn("full.md", names_since)
        self.assertIn("partial.md", names_since)
        self.assertNotIn("old.md", names_since)

        data_both, _ = self.run_mem_json(
            "search", "--and", "--since", "7", "deploy", "cache", "--json"
        )
        names_both = [os.path.basename(h["path"]) for h in self.all_hits(data_both)]
        self.assertEqual(names_both, ["full.md"])


class TestLargeMultiTopicFile(MemTestCase):
    """Requirement 6: Large multi-topic file (> 40KB, multiple # task groups)."""

    def setUp(self):
        super().setUp()
        self.store = os.path.join(self.home, ".codex", "memories")
        padding = "Filler prose line to grow file well past the 40KB threshold for multi-topic detection. " * 2

        lines = []
        # Task Group 1: only AlphaCrossTerm
        self.sec1_start = len(lines) + 1
        lines.append("# Task Group 1: Storage Migration")
        lines.append("Contains AlphaCrossTerm exclusively in section one.")
        for i in range(120):
            lines.append("S1 line {:03d}: {}".format(i, padding))
        self.sec1_end = len(lines)

        # Task Group 2: only BetaCrossTerm
        self.sec2_start = len(lines) + 1
        lines.append("# Task Group 2: Network Topology")
        lines.append("Contains BetaCrossTerm exclusively in section two.")
        for i in range(120):
            lines.append("S2 line {:03d}: {}".format(i, padding))
        self.sec2_end = len(lines)

        # Task Group 3: BOTH GammaPairTerm and DeltaPairTerm
        self.sec3_start = len(lines) + 1
        lines.append("# Task Group 3: Combined Incident")
        lines.append("## Root Cause")
        lines.append("First mention of GammaPairTerm in section three.")
        for i in range(60):
            lines.append("S3 line {:03d}: {}".format(i, padding))
        lines.append("## Resolution")
        lines.append("Second mention of DeltaPairTerm in section three.")
        for i in range(60):
            lines.append("S3b line {:03d}: {}".format(i, padding))
        self.sec3_end = len(lines)

        # Task Group 4: tail section
        self.sec4_start = len(lines) + 1
        lines.append("# Task Group 4: Postmortem")
        for i in range(60):
            lines.append("S4 line {:03d}: {}".format(i, padding))

        content = "\n".join(lines) + "\n"
        self.assertGreater(len(content.encode("utf-8")), 45000)

        self.mega_file = self.write_text(os.path.join(self.store, "MEMORY.md"), content)
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["codex"],
                "stores": {"codex": {"agent": "codex", "path": self.store}},
            }
        )

    def test_cross_section_terms_do_not_merge(self):
        data, _ = self.run_mem_json("search", "AlphaCrossTerm", "BetaCrossTerm", "--json")
        hits = self.all_hits(data)
        self.assertGreaterEqual(len(hits), 1)
        for h in hits:
            self.assertEqual(h["covered_groups"], 1)
            self.assertFalse(h["full_coverage"])

        # Strict --and MUST yield 0 hits because terms are in different sections
        data_and, _ = self.run_mem_json(
            "search", "--and", "AlphaCrossTerm", "BetaCrossTerm", "--json"
        )
        self.assertEqual(data_and["total_hits"], 0)

    def test_same_section_terms_produce_full_coverage_with_exact_bounds(self):
        backends = ("python", "rg") if HAS_RG else ("python",)
        for backend in backends:
            data, _ = self.run_mem_json(
                "search",
                "--backend",
                backend,
                "--and",
                "GammaPairTerm",
                "DeltaPairTerm",
                "--json",
            )
            hits = self.all_hits(data)
            self.assertEqual(len(hits), 1, "Expected 1 full-coverage hit on backend={}".format(backend))
            hit = hits[0]
            self.assertTrue(hit["full_coverage"])
            self.assertEqual(hit["covered_groups"], 2)
            self.assertEqual(hit["section_start"], self.sec3_start)
            self.assertEqual(hit["section_end"], self.sec3_end)


class TestShowMarkdownAndSafety(MemTestCase):
    """Requirement 7: mem show Markdown parsing, outlines, absolute line numbers, clamping."""

    def setUp(self):
        super().setUp()
        self.store = os.path.join(self.home, ".claude", "projects", "show", "memory")
        os.makedirs(self.store, exist_ok=True)
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:show": {"agent": "claude", "path": self.store}},
            }
        )

    def test_bom_crlf_and_exact_line_numbers(self):
        raw = (
            b"\xef\xbb\xbf"
            b"# First Heading\r\n"
            b"Line two content\r\n"
            b"Line three content\r\n"
            b"## Second Heading\r\n"
            b"Second body line\r\n"
        )
        fpath = self.write_bytes(os.path.join(self.store, "bom_crlf.md"), raw)

        data, _ = self.run_mem_json("show", fpath, "--lines", "1:3", "--json")
        self.assertTrue(data["ok"])
        self.assertEqual(data["start_line"], 1)
        self.assertEqual(data["end_line"], 3)
        self.assertEqual(data["total_lines"], 5)
        self.assertEqual(data["content"], "# First Heading\nLine two content\nLine three content")
        self.assertNotIn("\r", data["content"])
        self.assertNotIn("\ufeff", data["content"])

        sec, _ = self.run_mem_json("show", fpath, "--section", "Second Heading", "--json")
        self.assertEqual(sec["start_line"], 4)
        self.assertEqual(sec["end_line"], 5)
        self.assertEqual(sec["content"], "## Second Heading\nSecond body line")

    def test_fenced_code_blocks_and_non_headings(self):
        content = "\n".join(
            [
                "# Real Top",
                "```bash",
                "# fake backtick heading",
                "## another fake backtick",
                "```",
                "~~~python",
                "# fake tilde heading",
                "~~~",
                "#include <stdio.h>",
                "#123",
                "After code blocks",
                "## Real Next",
                "Next body",
                "",
            ]
        )
        fpath = self.write_text(os.path.join(self.store, "fences.md"), content)

        for fake in ("fake backtick heading", "fake tilde heading", "include", "123"):
            d, _ = self.run_mem_json("show", fpath, "--section", fake, "--json")
            self.assertEqual(d["mode"], "section_not_found", "Unexpectedly matched {!r}".format(fake))

        # Real Top must include the fenced blocks and non-headings through line 13 (before ## Real Next? No, ## is child of #)
        top, _ = self.run_mem_json("show", fpath, "--section", "Real Top", "--json")
        self.assertEqual(top["mode"], "section")
        self.assertIn("# fake backtick heading", top["content"])
        self.assertIn("# fake tilde heading", top["content"])
        self.assertIn("#include <stdio.h>", top["content"])

    def test_nested_headings_subtree(self):
        content = "\n".join(
            [
                "# Doc",
                "## Parent",
                "Parent intro",
                "### Child One",
                "Child one body",
                "#### Grandchild",
                "Grandchild body",
                "### Child Two",
                "Child two body",
                "## Sibling",
                "Sibling body",
                "# Another Top",
                "Top body",
                "",
            ]
        )
        fpath = self.write_text(os.path.join(self.store, "nested.md"), content)

        d, _ = self.run_mem_json("show", fpath, "--section", "Parent", "--json")
        self.assertEqual(d["start_line"], 2)
        self.assertEqual(d["end_line"], 9)
        self.assertIn("### Child One", d["content"])
        self.assertIn("#### Grandchild", d["content"])
        self.assertIn("### Child Two", d["content"])
        self.assertNotIn("## Sibling", d["content"])

        # Sibling stops at next higher-level heading (# Another Top)
        sib, _ = self.run_mem_json("show", fpath, "--section", "Sibling", "--json")
        self.assertEqual(sib["start_line"], 10)
        self.assertEqual(sib["end_line"], 11)
        self.assertNotIn("# Another Top", sib["content"])

    def test_duplicate_headings_reports_other_matches(self):
        content = "\n".join(
            [
                "# Log",
                "## Repeated",
                "First body",
                "## Middle",
                "Middle body",
                "## Repeated",
                "Second body",
                "## Repeated",
                "Third body",
                "",
            ]
        )
        fpath = self.write_text(os.path.join(self.store, "dups.md"), content)

        d, _ = self.run_mem_json("show", fpath, "--section", "Repeated", "--json")
        self.assertEqual(d["start_line"], 2)
        self.assertEqual(d["end_line"], 3)
        self.assertEqual(d["other_matches_total"], 2)
        other_lines = [m["line"] for m in d["other_matches"]]
        self.assertEqual(other_lines, [6, 8])

        # Plain-text output also notes other matching headings with line numbers
        proc = self.run_mem("show", fpath, "--section", "Repeated")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("L6", proc.stdout)
        self.assertIn("L8", proc.stdout)

    def test_large_file_outline_bounded(self):
        lines = ["# Mega Outline"]
        pad = "Padding text to exceed 40KB easily while keeping realistic Markdown structure. " * 3
        for i in range(1, 105):
            lines.append("## Topic {:03d}".format(i))
            lines.append("### Subtopic {:03d}".format(i))
            lines.append(pad)
            lines.append(pad)
        content = "\n".join(lines) + "\n"
        self.assertGreater(len(content.encode("utf-8")), 45000)
        fpath = self.write_text(os.path.join(self.store, "large_outline.md"), content)

        d, _ = self.run_mem_json("show", fpath, "--json")
        self.assertEqual(d["mode"], "outline")
        self.assertEqual(d["outline_depth"], 2)
        self.assertLessEqual(d["shown_headings"], 80)
        self.assertEqual(d["shown_headings"], 80)
        self.assertGreater(d["filtered_headings"], 80)
        for item in d["outline"]:
            self.assertLessEqual(item["level"], 2)

    def test_truncation_footer_uses_absolute_line_numbers(self):
        # Place "## Deep Section" at exact line 300
        lines = ["Preamble line {}".format(i) for i in range(1, 300)]
        lines.append("## Deep Section")
        for i in range(1, 51):
            lines.append("Deep body line {}".format(i))
        fpath = self.write_text(os.path.join(self.store, "deep_lines.md"), "\n".join(lines) + "\n")

        d, _ = self.run_mem_json(
            "show", fpath, "--section", "Deep Section", "--max-lines", "20", "--json"
        )
        self.assertEqual(d["start_line"], 300)
        self.assertEqual(d["end_line"], 319)
        self.assertTrue(d["truncated"])
        self.assertEqual(d["next_start"], 320)

        proc = self.run_mem("show", fpath, "--section", "Deep Section", "--max-lines", "20")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("300-319", proc.stdout)
        self.assertIn("--lines 320:339", proc.stdout)

    def test_max_chars_clamps_giant_single_line(self):
        giant = "X" * 50000
        fpath = self.write_text(os.path.join(self.store, "giant_line.md"), giant + "\n")

        d, _ = self.run_mem_json(
            "show", fpath, "--lines", "1:1", "--max-chars", "500", "--json"
        )
        self.assertTrue(d["ok"])
        self.assertTrue(d["truncated"])
        self.assertEqual(len(d["content"]), 500)

        # Also test full mode on a 30KB single line (< 40KB outline threshold)
        medium_giant = "Y" * 30000
        fpath2 = self.write_text(os.path.join(self.store, "giant_30k.md"), medium_giant + "\n")
        d2, _ = self.run_mem_json("show", fpath2, "--max-chars", "400", "--json")
        self.assertEqual(d2["mode"], "full")
        self.assertTrue(d2["truncated"])
        self.assertEqual(len(d2["content"]), 400)

    def test_section_and_lines_mutually_exclusive(self):
        fpath = self.write_text(os.path.join(self.store, "simple.md"), "# A\nbody\n")
        d, _ = self.run_mem_json(
            "show", fpath, "--section", "A", "--lines", "1:2", "--json", expected_rc=1
        )
        self.assertFalse(d["ok"])
        self.assertEqual(d["error"], "invalid_args")

        proc = self.run_mem("show", fpath, "--section", "A", "--lines", "1:2")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("mutually exclusive", proc.stderr.lower())


class TestSecurityAndLayers(MemTestCase):
    """Requirement 8: Security, access-control boundaries, symlinks, and Codex L3/L4 layers."""

    def setUp(self):
        super().setUp()
        self.claude_dir = os.path.join(self.home, ".claude", "projects", "sec", "memory")
        self.codex_dir = os.path.join(self.home, ".codex", "memories")
        os.makedirs(self.claude_dir, exist_ok=True)
        os.makedirs(self.codex_dir, exist_ok=True)

        self.write_text(os.path.join(self.claude_dir, "ok.md"), "# OK\nsafe content\n")
        self.write_text(os.path.join(self.codex_dir, "MEMORY.md"), "# Codex Index\nl0_marker\n")
        self.write_text(
            os.path.join(self.codex_dir, "raw_memories.md"),
            "# Raw\nCODEX_RAW_L3_SECRET\n",
        )
        self.write_text(
            os.path.join(self.codex_dir, "extensions", "MEMORY.md"),
            "# Ext\nCODEX_EXT_L4_SECRET\n",
        )

        # Outside secret files (outside any authorized store)
        self.outside_secret = self.write_text(
            os.path.join(self.home, "secret_outside.md"),
            "# Top Secret\nOUTSIDE_SECRET_TOKEN_777\n",
        )
        self.sibling_secret = self.write_text(
            os.path.join(os.path.dirname(self.claude_dir), "sibling_secret.md"),
            "# Sibling Secret\nTRAVERSAL_SECRET_TOKEN_888\n",
        )

        # Symlink file & symlink directory escaping store root
        self.outside_dir = os.path.join(self.root, "outside_dir")
        self.write_text(
            os.path.join(self.outside_dir, "escaped.md"),
            "# Escaped\nSYMLINK_DIR_SECRET_TOKEN\n",
        )
        self.symlink_file = os.path.join(self.claude_dir, "evil_link.md")
        os.symlink(self.outside_secret, self.symlink_file)
        self.symlink_dir = os.path.join(self.claude_dir, "evil_dir")
        os.symlink(self.outside_dir, self.symlink_dir)

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude", "codex"],
                "stores": {
                    "claude:sec": {"agent": "claude", "path": self.claude_dir},
                    "codex": {"agent": "codex", "path": self.codex_dir},
                },
            }
        )

    def test_show_refuses_file_outside_authorized_stores(self):
        d, _ = self.run_mem_json("show", self.outside_secret, "--json", expected_rc=3)
        self.assertFalse(d["ok"])
        self.assertEqual(d["error"], "forbidden")

        proc = self.run_mem("show", self.outside_secret)
        self.assertEqual(proc.returncode, 3)
        self.assertNotIn("OUTSIDE_SECRET_TOKEN_777", proc.stdout)
        self.assertNotIn("OUTSIDE_SECRET_TOKEN_777", proc.stderr)

    def test_show_refuses_path_traversal(self):
        d1, _ = self.run_mem_json("show", "../sibling_secret.md", "--json", expected_rc=3)
        self.assertFalse(d1["ok"])
        self.assertEqual(d1["error"], "forbidden")

        traversal_abs = os.path.join(self.claude_dir, "..", "sibling_secret.md")
        d2, _ = self.run_mem_json("show", traversal_abs, "--json", expected_rc=3)
        self.assertFalse(d2["ok"])
        self.assertEqual(d2["error"], "forbidden")

    def test_symlink_escape_blocked_across_all_commands(self):
        backends = ("python", "rg") if HAS_RG else ("python",)
        for backend in backends:
            for token in ("OUTSIDE_SECRET_TOKEN_777", "SYMLINK_DIR_SECRET_TOKEN"):
                sdata, _ = self.run_mem_json("search", "--backend", backend, "--json", token)
                self.assertEqual(
                    sdata["total_hits"],
                    0,
                    "Symlink escape leaked token {} via backend={}".format(token, backend),
                )

        recent, _ = self.run_mem_json("recent", "--days", "7", "--json")
        recent_paths = [i["path"] for i in recent["items"]]
        self.assertFalse(any("evil_link" in p or "secret_outside" in p or "escaped" in p for p in recent_paths))

        mdata, _ = self.run_mem_json("map", "--json")
        claude_store = [s for s in mdata["stores"] if s["key"] == "claude:sec"][0]
        self.assertEqual(claude_store["md_count"], 1)  # Only ok.md
        self.assertTrue(any("symlink" in w.lower() for w in mdata["warnings"]))

        # show rejects both relative and absolute symlink paths
        for target in ("evil_link.md", self.symlink_file):
            d, _ = self.run_mem_json("show", target, "--json", expected_rc=3)
            self.assertFalse(d["ok"])
            self.assertEqual(d["error"], "forbidden")

    def test_codex_extensions_memory_md_is_L4(self):
        # Default search does NOT see extensions/MEMORY.md
        d_def, _ = self.run_mem_json("search", "CODEX_EXT_L4_SECRET", "--json")
        self.assertEqual(d_def["total_hits"], 0)

        # --deep sees it as L4 (NOT L0!)
        d_deep, _ = self.run_mem_json("search", "--deep", "CODEX_EXT_L4_SECRET", "--json")
        self.assertEqual(d_deep["total_hits"], 1)
        hit = self.all_hits(d_deep)[0]
        self.assertEqual(hit["layer"], "L4")

        # Default show refuses with exit 3 & layer_restricted
        sh_def, _ = self.run_mem_json("show", "extensions/MEMORY.md", "--json", expected_rc=3)
        self.assertFalse(sh_def["ok"])
        self.assertEqual(sh_def["error"], "layer_restricted")

        # --deep show succeeds as L4
        sh_deep, _ = self.run_mem_json("show", "--deep", "extensions/MEMORY.md", "--json")
        self.assertTrue(sh_deep["ok"])
        self.assertEqual(sh_deep["layer"], "L4")
        self.assertIn("CODEX_EXT_L4_SECRET", sh_deep["content"])

    def test_codex_raw_memories_is_L3(self):
        # Hidden from default search & recent
        s_def, _ = self.run_mem_json("search", "CODEX_RAW_L3_SECRET", "--json")
        self.assertEqual(s_def["total_hits"], 0)

        r_def, _ = self.run_mem_json("recent", "--days", "7", "--json")
        self.assertFalse(any(i["path"].endswith("raw_memories.md") for i in r_def["items"]))

        # Blocked in default show
        sh_def, _ = self.run_mem_json("show", "raw_memories.md", "--json", expected_rc=3)
        self.assertFalse(sh_def["ok"])
        self.assertEqual(sh_def["error"], "layer_restricted")

        # Accessible with --raw
        s_raw, _ = self.run_mem_json("search", "--raw", "CODEX_RAW_L3_SECRET", "--json")
        self.assertEqual(s_raw["total_hits"], 1)
        self.assertEqual(self.all_hits(s_raw)[0]["layer"], "L3")

        r_raw, _ = self.run_mem_json("recent", "--days", "7", "--raw", "--json")
        self.assertTrue(any(i["path"].endswith("raw_memories.md") for i in r_raw["items"]))

        sh_raw, _ = self.run_mem_json("show", "--raw", "raw_memories.md", "--json")
        self.assertTrue(sh_raw["ok"])
        self.assertEqual(sh_raw["layer"], "L3")
        self.assertIn("CODEX_RAW_L3_SECRET", sh_raw["content"])


class TestDiscoveryModes(MemTestCase):
    """Requirement 9: Legacy v1 explicit default, auto + disabled override, init --path."""

    def test_legacy_v1_config_stays_explicit_and_doctor_reports_unregistered(self):
        old_dir = os.path.join(self.home, ".claude", "projects", "oldproj", "memory")
        new_dir = os.path.join(self.home, ".claude", "projects", "newproj", "memory")
        self.write_text(os.path.join(old_dir, "old.md"), "# Old\nOLDPROJ_TOKEN\n")
        self.write_text(os.path.join(new_dir, "new.md"), "# New\nNEWPROJ_TOKEN\n")

        # Legacy v1 config: NO "discovery" key, NO "schema_version"
        self.write_conf(
            {
                "agents": ["claude"],
                "stores": {"claude:oldproj": {"agent": "claude", "path": old_dir}},
            }
        )

        before = self.snapshot_tree(self.root)

        mdata, _ = self.run_mem_json("map", "--json")
        self.assertEqual(mdata["discovery"], "explicit")
        self.assertEqual(len(mdata["stores"]), 1)
        self.assertEqual(mdata["stores"][0]["key"], "claude:oldproj")

        sdata, _ = self.run_mem_json("search", "NEWPROJ_TOKEN", "--json")
        self.assertEqual(sdata["total_hits"], 0)

        doc, _ = self.run_mem_json("doctor", "--json")
        unreg_paths = [os.path.realpath(u["path"]) for u in doc["unregistered_stores"]]
        self.assertIn(os.path.realpath(new_dir), unreg_paths)

        after = self.snapshot_tree(self.root)
        self.assertEqual(before, after, "doctor or map/search modified files!")

    def test_auto_discovery_and_disabled_override(self):
        auto_dir = os.path.join(self.home, ".claude", "projects", "autoproj", "memory")
        blocked_dir = os.path.join(self.home, ".claude", "projects", "blockedproj", "memory")
        self.write_text(os.path.join(auto_dir, "a.md"), "# Auto\nAUTO_DISCOVERED_TOKEN\n")
        blocked_file = self.write_text(
            os.path.join(blocked_dir, "b.md"), "# Blocked\nDISABLED_STORE_TOKEN\n"
        )

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "auto",
                "agents": ["claude"],
                "stores": {
                    "claude:blockedproj": {
                        "agent": "claude",
                        "path": blocked_dir,
                        "disabled": True,
                    }
                },
            }
        )

        mdata, _ = self.run_mem_json("map", "--json")
        store_reals = [os.path.realpath(s["path"]) for s in mdata["stores"]]
        self.assertIn(os.path.realpath(auto_dir), store_reals)
        self.assertNotIn(os.path.realpath(blocked_dir), store_reals)

        s_ok, _ = self.run_mem_json("search", "AUTO_DISCOVERED_TOKEN", "--json")
        self.assertEqual(s_ok["total_hits"], 1)

        s_blk, _ = self.run_mem_json("search", "DISABLED_STORE_TOKEN", "--json")
        self.assertEqual(s_blk["total_hits"], 0)

        sh_blk, _ = self.run_mem_json("show", blocked_file, "--json", expected_rc=3)
        self.assertEqual(sh_blk["error"], "forbidden")

    def test_init_explicit_path_sets_agent_discovery_explicit(self):
        default_dir = os.path.join(self.home, ".claude", "projects", "defaultproj", "memory")
        custom_dir = os.path.join(self.root, "custom_claude_mem")
        self.write_text(os.path.join(default_dir, "def.md"), "# Def\nDEFAULT_CLAUDE_TOKEN\n")
        self.write_text(os.path.join(custom_dir, "cust.md"), "# Cust\nCUSTOM_CLAUDE_TOKEN\n")

        proc = self.run_mem("init", "--agents", "claude", "--path", "claude=" + custom_dir)
        self.assertEqual(proc.returncode, 0, proc.stderr)

        with open(self.conf_path, "r", encoding="utf-8") as fh:
            conf = json.load(fh)
        self.assertEqual(conf.get("agent_discovery", {}).get("claude"), "explicit")

        s_cust, _ = self.run_mem_json("search", "CUSTOM_CLAUDE_TOKEN", "--json")
        self.assertEqual(s_cust["total_hits"], 1)

        s_def, _ = self.run_mem_json("search", "DEFAULT_CLAUDE_TOKEN", "--json")
        self.assertEqual(s_def["total_hits"], 0)


class TestRecent(MemTestCase):
    """Requirement 10: mem recent sorting, case-insensitive + alias filtering, layer boundary."""

    def test_recent_sorting_aliases_and_layers(self):
        claude_dir = os.path.join(self.home, ".claude", "projects", "rec", "memory")
        codex_dir = os.path.join(self.home, ".codex", "memories")
        now = time.time()

        self.write_aliases(["postgres\tpg|PostgreSQL"])

        self.write_text(
            os.path.join(claude_dir, "newest.md"),
            "# Newest\nUsing PostgreSQL pool.\n",
            mtime=now - 60,
        )
        self.write_text(
            os.path.join(claude_dir, "middle.md"),
            "# Middle\nPlain note about pg indexes.\n",
            mtime=now - 3600,
        )
        self.write_text(
            os.path.join(claude_dir, "older.md"),
            "# Older\nUnrelated note.\n",
            mtime=now - 86400 * 2,
        )
        self.write_text(
            os.path.join(claude_dir, "too_old.md"),
            "# Too Old\nPostgreSQL from last month.\n",
            mtime=now - 86400 * 20,
        )
        self.write_text(
            os.path.join(codex_dir, "raw_memories.md"),
            "# Raw\nPostgreSQL raw log.\n",
            mtime=now - 10,
        )

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude", "codex"],
                "stores": {
                    "claude:rec": {"agent": "claude", "path": claude_dir},
                    "codex": {"agent": "codex", "path": codex_dir},
                },
            }
        )

        # Unfiltered recent --days 7: strictly newest-first, excludes too_old.md & L3 raw_memories.md
        d_all, _ = self.run_mem_json("recent", "--days", "7", "--json")
        names_all = [os.path.basename(i["path"]) for i in d_all["items"]]
        self.assertEqual(names_all, ["newest.md", "middle.md", "older.md"])
        mtimes = [i["mtime"] for i in d_all["items"]]
        self.assertEqual(mtimes, sorted(mtimes, reverse=True))
        self.assertGreater(mtimes[0], mtimes[1])
        self.assertGreater(mtimes[1], mtimes[2])

        # Case-insensitive + alias-aware filter ("POSTGRES" matches "PostgreSQL" and "pg")
        d_filt, _ = self.run_mem_json("recent", "--days", "7", "--json", "POSTGRES")
        names_filt = [os.path.basename(i["path"]) for i in d_filt["items"]]
        self.assertEqual(names_filt, ["newest.md", "middle.md"])


class TestDoctor(MemTestCase):
    """Requirement 11: mem doctor is strictly read-only and detects all target issues."""

    def test_doctor_read_only_and_detections(self):
        ok_dir = os.path.join(self.home, ".claude", "projects", "okproj", "memory")
        missing_dir = os.path.join(self.home, ".claude", "projects", "goneproj", "memory")
        unreg_dir = os.path.join(self.home, ".claude", "projects", "unregproj", "memory")

        # Oversized file >= 200KB
        big_content = "# Oversized\n" + ("A" * 205000) + "\n"
        self.write_text(os.path.join(ok_dir, "huge.md"), big_content)
        self.write_text(os.path.join(unreg_dir, "new.md"), "# Unregistered\nbody\n")

        # Outdated instruction block in ~/.claude/CLAUDE.md
        self.write_text(
            os.path.join(self.home, ".claude", "CLAUDE.md"),
            "# User rules\n<!-- mem:begin -->\nold outdated block\n<!-- mem:end -->\n",
        )

        # Legacy broad Bash(mem:*) allowlist in ~/.claude/settings.json
        self.write_text(
            os.path.join(self.home, ".claude", "settings.json"),
            json.dumps({"permissions": {"allow": ["Bash(mem:*)"]}}, indent=2) + "\n",
        )

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {
                    "claude:okproj": {"agent": "claude", "path": ok_dir},
                    "claude:goneproj": {"agent": "claude", "path": missing_dir},
                },
            }
        )

        before = self.snapshot_tree(self.root)

        doc_json, _ = self.run_mem_json("doctor", "--json")
        doc_text = self.run_mem("doctor")
        self.assertEqual(doc_text.returncode, 0)

        after = self.snapshot_tree(self.root)
        self.assertEqual(before, after, "mem doctor must be strictly read-only!")

        # Verify detections
        self.assertTrue(
            any("goneproj" in w for w in doc_json["warnings"]),
            "Missing store not reported in warnings: {}".format(doc_json["warnings"]),
        )
        self.assertTrue(
            any(os.path.realpath(u["path"]) == os.path.realpath(unreg_dir) for u in doc_json["unregistered_stores"]),
            "Unregistered store not reported: {}".format(doc_json["unregistered_stores"]),
        )
        self.assertTrue(
            any(ov["path"].endswith("huge.md") and ov["size"] >= 200000 for ov in doc_json["oversized_files"]),
            "Oversized file not detected: {}".format(doc_json["oversized_files"]),
        )
        self.assertTrue(
            any("Bash(mem:*)" in w for w in doc_json["warnings"]),
            "Legacy broad allowlist not detected: {}".format(doc_json["warnings"]),
        )
        claude_inst = [i for i in doc_json["instructions"] if i["agent"] == "claude"]
        self.assertEqual(len(claude_inst), 1)
        self.assertEqual(claude_inst[0]["status"], "outdated")


class TestInstall(MemTestCase):
    """Requirement 12: mem install dry-run, idempotent --apply, tightened allowlist, corrupted JSON."""

    def setUp(self):
        super().setUp()
        self.store = os.path.join(self.home, ".claude", "projects", "inst", "memory")
        self.write_text(os.path.join(self.store, "m.md"), "# M\nhi\n")
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude", "codex"],
                "stores": {"claude:inst": {"agent": "claude", "path": self.store}},
            }
        )
        self.claude_md = os.path.join(self.home, ".claude", "CLAUDE.md")
        self.claude_settings = os.path.join(self.home, ".claude", "settings.json")
        self.codex_md = os.path.join(self.home, ".codex", "AGENTS.md")

    def test_install_dry_run_writes_nothing(self):
        before = self.snapshot_tree(self.root)
        proc = self.run_mem("install")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        after = self.snapshot_tree(self.root)
        self.assertEqual(before, after, "mem install dry-run must not write anything!")
        self.assertFalse(os.path.exists(self.claude_md))
        self.assertFalse(os.path.exists(self.claude_settings))

    def test_install_apply_idempotent_and_tightened_allowlist(self):
        # Pre-existing CLAUDE.md with surrounding content and an outdated block
        self.write_text(
            self.claude_md,
            "# Top Custom Rules\nKeep me above.\n\n<!-- mem:begin -->\nstale v1\n<!-- mem:end -->\n\n# Footer Custom Rules\nKeep me below.\n",
        )

        p1 = self.run_mem("install", "--apply")
        self.assertEqual(p1.returncode, 0, p1.stderr)

        with open(self.claude_md, "r", encoding="utf-8") as fh:
            first_claude_md = fh.read()
        self.assertIn("# Top Custom Rules\nKeep me above.", first_claude_md)
        self.assertIn("# Footer Custom Rules\nKeep me below.", first_claude_md)
        self.assertEqual(first_claude_md.count("<!-- mem:begin -->"), 1)
        self.assertEqual(first_claude_md.count("<!-- mem:end -->"), 1)
        self.assertNotIn("stale v1", first_claude_md)

        # Codex AGENTS.md created cleanly
        self.assertTrue(os.path.exists(self.codex_md))

        # Tightened read-only Claude allowlist (NO blanket Bash(mem:*))
        with open(self.claude_settings, "r", encoding="utf-8") as fh:
            settings = json.load(fh)
        allow = settings["permissions"]["allow"]
        expected_rules = [
            "Bash(mem map*)",
            "Bash(mem search*)",
            "Bash(mem show*)",
            "Bash(mem recent*)",
            "Bash(mem doctor*)",
        ]
        for rule in expected_rules:
            self.assertIn(rule, allow)
        self.assertNotIn("Bash(mem:*)", allow)
        self.assertFalse(any("snapshot" in r or "install" in r or "init" in r for r in allow))

        # Re-run --apply: must be strictly idempotent
        p2 = self.run_mem("install", "--apply")
        self.assertEqual(p2.returncode, 0, p2.stderr)
        with open(self.claude_md, "r", encoding="utf-8") as fh:
            second_claude_md = fh.read()
        self.assertEqual(first_claude_md, second_claude_md)
        with open(self.claude_settings, "r", encoding="utf-8") as fh:
            second_settings = json.load(fh)
        self.assertEqual(settings, second_settings)

    def test_install_corrupted_settings_json_fails_gracefully(self):
        bad_raw = "{not valid json at all\n"
        self.write_text(self.claude_settings, bad_raw)

        proc = self.run_mem("install", "--apply")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("invalid json", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

        # Corrupted settings.json must remain untouched
        with open(self.claude_settings, "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), bad_raw)


class TestSnapshot(MemTestCase):
    """Requirement 13: mem snapshot commits explicit git store, ignores auto store, handles clean."""

    def _init_git_repo(self, path):
        os.makedirs(path, exist_ok=True)
        for cmd in (
            ["git", "init"],
            ["git", "config", "user.name", "Test User"],
            ["git", "config", "user.email", "test@example.com"],
        ):
            r = subprocess.run(cmd, cwd=path, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, "git setup failed: {}".format(r.stderr))

    def test_snapshot_explicit_only_and_clean_status(self):
        explicit_store = os.path.join(self.home, ".claude", "projects", "explicit_repo", "memory")
        auto_store = os.path.join(self.home, ".claude", "projects", "auto_repo", "memory")

        self._init_git_repo(explicit_store)
        self._init_git_repo(auto_store)

        self.write_text(os.path.join(explicit_store, "fact.md"), "# Fact\nv1\n")
        self.write_text(os.path.join(auto_store, "auto_fact.md"), "# Auto\nv1\n")

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "auto",
                "agents": ["claude"],
                "stores": {
                    "claude:explicit_repo": {"agent": "claude", "path": explicit_store},
                },
            }
        )

        # First snapshot commits explicit_store, ignores auto_store
        p1 = self.run_mem("snapshot")
        self.assertEqual(p1.returncode, 0, p1.stderr)
        self.assertIn("snapshotted", p1.stdout.lower())

        st_exp = subprocess.run(
            ["git", "-C", explicit_store, "status", "--porcelain"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(st_exp.stdout.strip(), "")

        log_exp = subprocess.run(
            ["git", "-C", explicit_store, "log", "-1", "--format=%s"],
            capture_output=True,
            text=True,
        )
        self.assertTrue(log_exp.stdout.strip().startswith("mem snapshot "))

        # Auto-discovered repo must NOT be touched or committed
        st_auto = subprocess.run(
            ["git", "-C", auto_store, "status", "--porcelain"],
            capture_output=True,
            text=True,
        )
        self.assertIn("auto_fact.md", st_auto.stdout)

        # Second snapshot when clean reports no changes and adds no new commit
        rev_before = subprocess.run(
            ["git", "-C", explicit_store, "rev-list", "--count", "HEAD"],
            capture_output=True,
            text=True,
        ).stdout.strip()

        p2 = self.run_mem("snapshot")
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertIn("no changes", p2.stdout.lower())

        rev_after = subprocess.run(
            ["git", "-C", explicit_store, "rev-list", "--count", "HEAD"],
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.assertEqual(rev_before, rev_after)


class TestAstraAuditRegressions(MemTestCase):
    """Regression tests for every high/medium finding from Astra final code audit."""

    def test_ci_requires_rg_when_env_set(self):
        if os.environ.get("MEM_REQUIRE_RG") == "1":
            self.assertTrue(HAS_RG, "MEM_REQUIRE_RG=1 is set but ripgrep (rg) is not available on PATH")

    def test_h1_autodiscovery_rejects_symlinked_memory_dirs(self):
        outside = os.path.join(self.root, "outside_secret_dir")
        self.write_text(os.path.join(outside, "secret.md"), "# Secret\nH1_SYMLINK_ESCAPE_TOKEN\n")

        proj_parent = os.path.join(self.home, ".claude", "projects", "evil_proj")
        os.makedirs(proj_parent, exist_ok=True)
        os.symlink(outside, os.path.join(proj_parent, "memory"))

        # Also test intermediate directory symlink
        evil_proj_link = os.path.join(self.home, ".claude", "projects", "evil_parent_link")
        outside_parent = os.path.join(self.root, "outside_parent")
        self.write_text(os.path.join(outside_parent, "memory", "secret2.md"), "# Secret2\nH1_PARENT_SYMLINK_TOKEN\n")
        os.symlink(outside_parent, evil_proj_link)

        # init must ignore symlinked dirs
        p_init = self.run_mem("init", "--agents", "claude", "--discovery", "auto")
        self.assertEqual(p_init.returncode, 0, p_init.stderr)
        with open(self.conf_path, encoding="utf-8") as fh:
            conf = json.load(fh)
        self.assertEqual(conf["stores"], {})

        # search under auto discovery must NOT read either symlinked dir
        for token in ("H1_SYMLINK_ESCAPE_TOKEN", "H1_PARENT_SYMLINK_TOKEN"):
            for backend in ("python", "rg"):
                if backend == "rg" and not HAS_RG:
                    continue
                data, _ = self.run_mem_json("search", token, "--backend", backend, "--json")
                self.assertEqual(data["total_hits"], 0)
                self.assertTrue(any("symlink" in w.lower() for w in data["warnings"]))

    def test_h2_safe_read_lines_dirfd_and_no_fd_leak(self):
        import importlib.machinery
        import importlib.util

        loader = importlib.machinery.SourceFileLoader("mem_mod_h2", MEM_BIN)
        spec = importlib.util.spec_from_loader("mem_mod_h2", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        store = os.path.join(self.root, "store_h2")
        sub = os.path.join(store, "nested", "dir")
        os.makedirs(sub, exist_ok=True)
        target = os.path.join(sub, "note.md")
        self.write_text(target, "# OK\nhello\n")

        store_link = os.path.join(self.root, "store_h2_link")
        os.symlink(store, store_link)

        fd_dir = "/dev/fd" if os.path.isdir("/dev/fd") else ("/proc/self/fd" if os.path.isdir("/proc/self/fd") else None)
        fd_before = len(os.listdir(fd_dir)) if fd_dir else None

        self.assertEqual(mod.safe_read_lines(os.path.realpath(target), os.path.realpath(store)), ["# OK", "hello"])
        # Symlinked root must be refused (O_NOFOLLOW on root)
        self.assertIsNone(mod.safe_read_lines(os.path.join(store_link, "nested", "dir", "note.md"), store_link))
        # Reading a directory via safe_read_lines must return None without leaking FDs
        self.assertIsNone(mod.safe_read_lines(os.path.realpath(sub), os.path.realpath(store)))
        # NUL byte in path must return None without raising or leaking FDs
        self.assertIsNone(mod.safe_read_lines(os.path.join(os.path.realpath(store), "bad\x00.md"), os.path.realpath(store)))
        # Out-of-root path must return None
        outside = os.path.join(self.root, "outside.md")
        self.write_text(outside, "nope\n")
        self.assertIsNone(mod.safe_read_lines(os.path.realpath(outside), os.path.realpath(store)))

        if fd_dir:
            fd_after = len(os.listdir(fd_dir))
            self.assertEqual(fd_after, fd_before, "FD leak detected: before={} after={}".format(fd_before, fd_after))

    def test_h3_snapshot_resolves_relative_path_from_conf_dir_not_cwd(self):
        # Store lives relative to CONF_DIR: "rel_store"
        conf_rel_store = os.path.join(self.conf_dir, "rel_store")
        # Decoy git repo with the exact same relative name inside a separate CWD
        cwd_dir = os.path.join(self.root, "work_cwd")
        cwd_decoy = os.path.join(cwd_dir, "rel_store")
        for repo in (conf_rel_store, cwd_decoy):
            os.makedirs(repo, exist_ok=True)
            for cmd in (
                ["git", "init"],
                ["git", "config", "user.name", "Test User"],
                ["git", "config", "user.email", "test@example.com"],
            ):
                subprocess.run(cmd, cwd=repo, check=True, capture_output=True)

        self.write_text(os.path.join(conf_rel_store, "real.md"), "# Real\n")
        self.write_text(os.path.join(cwd_decoy, "decoy.md"), "# Decoy\n")

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"rel": {"agent": "claude", "path": "rel_store"}},
            }
        )

        p = self.run_mem("snapshot", cwd=cwd_dir)
        self.assertEqual(p.returncode, 0, p.stderr)

        # CONF_DIR/rel_store must be committed
        st_real = subprocess.run(["git", "-C", conf_rel_store, "status", "--porcelain"], capture_output=True, text=True)
        self.assertEqual(st_real.stdout.strip(), "")
        # CWD/rel_store decoy must remain untouched/uncommitted
        st_decoy = subprocess.run(["git", "-C", cwd_decoy, "status", "--porcelain"], capture_output=True, text=True)
        self.assertIn("decoy.md", st_decoy.stdout)

    def test_m1_layer_isolation_in_map_doctor_and_rg(self):
        codex_dir = os.path.join(self.home, ".codex", "memories")
        self.write_text(os.path.join(codex_dir, "MEMORY.md"), "# Index\nL0_VISIBLE\n")
        self.write_text(os.path.join(codex_dir, "raw_memories.md"), "# Raw\n" + ("L3_BIG_SECRET " * 20000) + "\n")
        self.write_text(os.path.join(codex_dir, "extensions", "MEMORY.md"), "# Ext\n" + ("L4_BIG_SECRET " * 20000) + "\n")

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["codex"],
                "stores": {"codex": {"agent": "codex", "path": codex_dir}},
            }
        )

        # map without --raw/--deep excludes raw_memories.md and extensions/
        m_default, _ = self.run_mem_json("map", "--json")
        self.assertEqual(m_default["stores"][0]["md_count"], 1)
        codex_file_names = [f["name"] for f in m_default["codex"][0]["files"]]
        self.assertNotIn("raw_memories.md", codex_file_names)

        # map with --raw includes raw_memories.md
        m_raw, _ = self.run_mem_json("map", "--raw", "--json")
        self.assertEqual(m_raw["stores"][0]["md_count"], 2)
        self.assertIn("raw_memories.md", [f["name"] for f in m_raw["codex"][0]["files"]])

        # doctor without --raw/--deep must NOT inspect oversized L3/L4 files
        d_default, _ = self.run_mem_json("doctor", "--json")
        self.assertEqual(d_default["oversized_files"], [])
        d_all, _ = self.run_mem_json("doctor", "--raw", "--deep", "--json")
        self.assertEqual(len(d_all["oversized_files"]), 2)

        # rg search without --raw/--deep must not match L3 or L4
        if HAS_RG:
            self.assertEqual(self.run_mem_json("search", "L3_BIG_SECRET", "--backend", "rg", "--json")[0]["total_hits"], 0)
            self.assertEqual(self.run_mem_json("search", "L4_BIG_SECRET", "--backend", "rg", "--json")[0]["total_hits"], 0)
            self.assertGreater(self.run_mem_json("search", "L3_BIG_SECRET", "--raw", "--backend", "rg", "--json")[0]["total_hits"], 0)
            self.assertGreater(self.run_mem_json("search", "L4_BIG_SECRET", "--deep", "--backend", "rg", "--json")[0]["total_hits"], 0)

    def test_m2_grok_legacy_broad_allowlist_warned_even_with_new_rules(self):
        store = os.path.join(self.home, ".grok", "memory-v2")
        self.write_text(os.path.join(store, "a.md"), "# Grok\nhi\n")
        grok_cfg = os.path.join(self.home, ".grok", "config.toml")
        self.write_text(
            grok_cfg,
            '[permission]\nallow = ["Bash(mem *)", "Bash(mem map*)", "Bash(mem search*)", "Bash(mem show*)", "Bash(mem recent*)", "Bash(mem doctor*)"]\n',
        )
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["grok"],
                "stores": {"grok": {"agent": "grok", "path": store}},
            }
        )
        p_inst = self.run_mem("install")
        self.assertEqual(p_inst.returncode, 0)
        self.assertIn("Bash(mem *)", p_inst.stdout)

        d, _ = self.run_mem_json("doctor", "--json")
        self.assertTrue(any("Bash(mem *)" in w for w in d["warnings"]))

    def test_m3_json_structured_errors_for_unconfigured_and_invalid_agent(self):
        # Remove config so mem is unconfigured
        if os.path.exists(self.conf_path):
            os.unlink(self.conf_path)
        for subcmd in (["map", "--json"], ["doctor", "--json"], ["search", "foo", "--json"], ["recent", "--json"]):
            p = self.run_mem(*subcmd)
            self.assertEqual(p.returncode, 2)
            payload = json.loads(p.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"], "unconfigured")

        # Invalid --agent with --json returns structured JSON error
        store = os.path.join(self.home, ".claude", "projects", "p1", "memory")
        self.write_text(os.path.join(store, "a.md"), "# A\nhi\n")
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:p1": {"agent": "claude", "path": store}},
            }
        )
        for subcmd in (["map", "--agent", "bogus", "--json"], ["search", "hi", "--agent", "bogus", "--json"], ["recent", "--agent", "bogus", "--json"]):
            p = self.run_mem(*subcmd)
            self.assertEqual(p.returncode, 1)
            payload = json.loads(p.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"], "invalid_agent")

    def test_m4_commonmark_headings_csharp_and_seven_hashes(self):
        store = os.path.join(self.home, ".claude", "projects", "mdtest", "memory")
        fp = os.path.join(store, "headings.md")
        self.write_text(
            fp,
            "# C#\n"
            "CSharp body line.\n"
            "## Closing Strip ##\n"
            "Trimmed body.\n"
            "#######\n"
            "Seven hashes is plain text, not a heading.\n"
            "## Next\n"
            "Next section.\n",
        )
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:mdtest": {"agent": "claude", "path": store}},
            }
        )
        # "# C#" must keep exact title "C#"
        d1, _ = self.run_mem_json("show", fp, "--section", "C#", "--json")
        self.assertEqual(d1["heading"], "C#")
        self.assertIn("CSharp body line.", d1["content"])
        self.assertIn("#######", d1["content"])

        # "## Closing Strip ##" strips optional closing hashes separated by space, AND does not stop at "#######"
        d2, _ = self.run_mem_json("show", fp, "--section", "Closing Strip", "--json")
        self.assertEqual(d2["heading"], "Closing Strip")
        self.assertIn("Seven hashes is plain text", d2["content"])
        self.assertNotIn("Next section.", d2["content"])

    def test_h4_init_relative_path_saved_as_absolute_and_matches_read(self):
        sub_dir = os.path.join(self.root, "custom_rel_target")
        self.write_text(os.path.join(sub_dir, "real_only.md"), "# Real\nH4_TARGET_MARKER\n")
        # Decoy inside CONF_DIR so relative resolution would have picked the wrong dir
        self.write_text(os.path.join(self.conf_dir, "decoy_conf.md"), "# Decoy\nH4_WRONG_CONF_DIR\n")

        p = self.run_mem("init", "--agents", "demo", "--path", "demo=.", cwd=sub_dir)
        self.assertEqual(p.returncode, 0, p.stderr)

        with open(self.conf_path, encoding="utf-8") as fh:
            conf = json.load(fh)
        saved_path = conf["stores"]["demo"]["path"]
        self.assertTrue(os.path.isabs(saved_path))
        self.assertEqual(os.path.realpath(saved_path), os.path.realpath(sub_dir))

        m, _ = self.run_mem_json("map", "--json")
        self.assertEqual(m["stores"][0]["md_count"], 1)
        s_ok, _ = self.run_mem_json("search", "H4_TARGET_MARKER", "--json")
        self.assertEqual(s_ok["total_hits"], 1)
        s_bad, _ = self.run_mem_json("search", "H4_WRONG_CONF_DIR", "--json")
        self.assertEqual(s_bad["total_hits"], 0)

        # Symlinked --path must be rejected by init
        sym = os.path.join(self.root, "sym_custom")
        os.symlink(sub_dir, sym)
        p_sym = self.run_mem("init", "--agents", "demo", "--path", "demo=" + sym)
        self.assertNotEqual(p_sym.returncode, 0)

    def test_h5_configured_symlink_root_rejected_across_all_commands(self):
        real_target = os.path.join(self.root, "symlink_target_repo")
        os.makedirs(real_target, exist_ok=True)
        for cmd in (
            ["git", "init"],
            ["git", "config", "user.name", "Test User"],
            ["git", "config", "user.email", "test@example.com"],
        ):
            subprocess.run(cmd, cwd=real_target, check=True, capture_output=True)
        self.write_text(os.path.join(real_target, "secret.md"), "# Secret\nH5_SYMLINK_ROOT_TOKEN\n")

        sym_root = os.path.join(self.home, ".claude", "projects", "p_link", "memory")
        os.makedirs(os.path.dirname(sym_root), exist_ok=True)
        os.symlink(real_target, sym_root)

        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:p_link": {"agent": "claude", "path": sym_root}},
            }
        )

        # map excludes symlinked root and warns
        m, _ = self.run_mem_json("map", "--json")
        self.assertEqual(m["stores"], [])
        self.assertTrue(any("symlink" in w.lower() for w in m["warnings"]))

        # search (both backends) returns 0 hits
        for backend in ("python", "rg"):
            if backend == "rg" and not HAS_RG:
                continue
            s, _ = self.run_mem_json("search", "H5_SYMLINK_ROOT_TOKEN", "--backend", backend, "--json")
            self.assertEqual(s["total_hits"], 0)

        # show rejects file inside symlinked root
        p_show = self.run_mem("show", os.path.join(sym_root, "secret.md"), "--json")
        self.assertEqual(p_show.returncode, 3)

        # snapshot must NOT commit symlinked root
        p_snap = self.run_mem("snapshot")
        self.assertEqual(p_snap.returncode, 0)
        st = subprocess.run(["git", "-C", real_target, "status", "--porcelain"], capture_output=True, text=True)
        self.assertIn("secret.md", st.stdout)

    def test_m5_agent_list_disabled_subdir_and_empty_agent_filter(self):
        parent_store = os.path.join(self.home, ".claude", "projects", "parent", "memory")
        disabled_sub = os.path.join(parent_store, "private_sub")
        disabled_glob_sub = os.path.join(parent_store, "private[1]")
        residual_codex = os.path.join(self.home, ".codex", "memories")
        os.makedirs(residual_codex, exist_ok=True)
        for cmd in (
            ["git", "init"],
            ["git", "config", "user.name", "Test User"],
            ["git", "config", "user.email", "test@example.com"],
        ):
            subprocess.run(cmd, cwd=residual_codex, check=True, capture_output=True)

        self.write_text(os.path.join(parent_store, "public.md"), "# Public\nM5_PUBLIC_OK\n")
        self.write_text(os.path.join(disabled_sub, "blocked.md"), "# Blocked\nM5_DISABLED_SUB_SECRET\n")
        self.write_text(os.path.join(disabled_glob_sub, "blocked_glob.md"), "# BlockedGlob\nM5_DISABLED_GLOB_SECRET\n")
        self.write_text(os.path.join(residual_codex, "MEMORY.md"), "# Residual\nM5_RESIDUAL_CODEX_SECRET\n")

        # agents only authorizes claude; codex store is residual; private_sub and private[1] are disabled
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {
                    "claude:parent": {"agent": "claude", "path": parent_store},
                    "claude:sub": {"agent": "claude", "path": disabled_sub, "disabled": True},
                    "claude:sub_glob": {"agent": "claude", "path": disabled_glob_sub, "disabled": True},
                    "codex": {"agent": "codex", "path": residual_codex},
                },
            }
        )

        # 1. Residual codex store and disabled subdirs (including glob metachar name) must NOT be searched
        for backend in ("python", "rg"):
            if backend == "rg" and not HAS_RG:
                continue
            self.assertEqual(self.run_mem_json("search", "M5_RESIDUAL_CODEX_SECRET", "--backend", backend, "--json")[0]["total_hits"], 0)
            self.assertEqual(self.run_mem_json("search", "M5_DISABLED_SUB_SECRET", "--backend", backend, "--json")[0]["total_hits"], 0)
            self.assertEqual(self.run_mem_json("search", "M5_DISABLED_GLOB_SECRET", "--backend", backend, "--json")[0]["total_hits"], 0)
            self.assertEqual(self.run_mem_json("search", "M5_PUBLIC_OK", "--backend", backend, "--json")[0]["total_hits"], 1)

        # Verify rg itself skips private[1] at scan time when using escaped --glob anchored to store cwd
        if HAS_RG:
            import importlib.machinery
            import importlib.util

            loader = importlib.machinery.SourceFileLoader("mem_mod_m5", MEM_BIN)
            spec = importlib.util.spec_from_loader("mem_mod_m5", loader)
            mod = importlib.util.module_from_spec(spec)
            loader.exec_module(mod)
            esc = mod.escape_rg_glob("private[1]")
            rg_p = subprocess.run(
                ["rg", "--files", "--glob", "*.md", "--glob", "!/{}/**".format(esc), "--", "."],
                cwd=parent_store,
                capture_output=True,
                text=True,
            )
            self.assertEqual(rg_p.returncode, 0)
            self.assertNotIn("blocked_glob.md", rg_p.stdout)

        # show & recent must not expose disabled subdir
        self.assertEqual(self.run_mem("show", os.path.join(disabled_sub, "blocked.md"), "--json").returncode, 3)
        rec_data, _ = self.run_mem_json("recent", "--days", "30", "--json")
        rec_paths = [item["path"] for item in rec_data["items"]]
        self.assertFalse(any("blocked.md" in p for p in rec_paths))
        self.assertFalse(any("MEMORY.md" in p for p in rec_paths))

        # snapshot must not touch residual codex repo
        self.run_mem("snapshot")
        st_cx = subprocess.run(["git", "-C", residual_codex, "status", "--porcelain"], capture_output=True, text=True)
        self.assertIn("MEMORY.md", st_cx.stdout)

        # 2. Empty / comma-only / whitespace --agent must error cleanly (not fall back to all stores)
        for bad_val in ("", ",", "   ", " , "):
            p = self.run_mem("search", "M5_PUBLIC_OK", "--agent=" + bad_val, "--json")
            self.assertEqual(p.returncode, 1)
            payload = json.loads(p.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"], "invalid_agent")

    def test_m6_grok_indented_permission_table_not_duplicated(self):
        store = os.path.join(self.home, ".grok", "memory-v2")
        self.write_text(os.path.join(store, "a.md"), "# Grok\nhi\n")
        grok_cfg = os.path.join(self.home, ".grok", "config.toml")
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["grok"],
                "stores": {"grok": {"agent": "grok", "path": store}},
            }
        )
        for sample in (
            '  [permission]\n  allow = ["Bash(ls *)"]\n',
            '["permission"]\nallow = ["Bash(ls *)"]\n',
            "broken = [\n",
        ):
            self.write_text(grok_cfg, sample)
            p = self.run_mem("install", "--apply")
            self.assertEqual(p.returncode, 0, p.stderr)
            with open(grok_cfg, encoding="utf-8") as fh:
                after = fh.read()
            self.assertEqual(after, sample, "Existing/broken Grok TOML must not be corrupted: {!r}".format(sample))

        # Fresh/missing config.toml is created cleanly with read-only rules
        os.unlink(grok_cfg)
        p_new = self.run_mem("install", "--apply")
        self.assertEqual(p_new.returncode, 0, p_new.stderr)
        with open(grok_cfg, encoding="utf-8") as fh:
            created = fh.read()
        self.assertIn("[permission]", created)
        self.assertIn("Bash(mem search*)", created)
        self.assertNotIn("Bash(mem *)", created)

    def test_low1_large_file_two_headings_section_scoping(self):
        store = os.path.join(self.home, ".claude", "projects", "two_h", "memory")
        fp = os.path.join(store, "big_two.md")
        pad = ("filler content line for size padding\n" * 650)
        self.write_text(fp, "# Topic Alpha\nALPHA_ONLY_TOKEN\n" + pad + "# Topic Beta\nBETA_ONLY_TOKEN\n" + pad)
        self.assertGreater(os.path.getsize(fp), 40000)
        self.write_conf(
            {
                "schema_version": 2,
                "discovery": "explicit",
                "agents": ["claude"],
                "stores": {"claude:two_h": {"agent": "claude", "path": store}},
            }
        )
        s, _ = self.run_mem_json("search", "ALPHA_ONLY_TOKEN", "BETA_ONLY_TOKEN", "--and", "--json")
        self.assertEqual(s["total_hits"], 0)


if __name__ == "__main__":
    unittest.main()
