#!/usr/bin/env python3
"""record_release.py 단위 테스트. 실행: python3 -m unittest discover -s .github/actions/wiki-release"""

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import record_release as rr


class TopicSlugTest(unittest.TestCase):
    def test_semver_tag(self):
        self.assertEqual(rr.topic_for_tag("v1.6.0"), "release-v1-6-0")

    def test_prefixed_tag(self):
        self.assertEqual(rr.topic_for_tag("manager-v0.7.24"), "release-manager-v0-7-24")
        self.assertEqual(rr.topic_for_tag("bot-v0.5.8"), "release-bot-v0-5-8")

    def test_uppercase_and_underscores(self):
        self.assertEqual(rr.topic_for_tag("V2.0.0_RC1"), "release-v2-0-0-rc1")


class ReleaseTagTest(unittest.TestCase):
    def test_accepts_release_tags(self):
        for tag in ("v1.6.0", "0.7.13", "manager-v0.7.24", "v1.0.0-rc.1", "temi-v0.2.46"):
            self.assertTrue(rr.is_release_tag(tag), tag)

    def test_rejects_branch_names(self):
        for ref in ("main", "feat/wiki-release-action", "", "release", "v1.6"):
            self.assertFalse(rr.is_release_tag(ref), ref)


class ExtractPrsTest(unittest.TestCase):
    def test_hash_refs_deduped_in_order(self):
        notes = "* feat: x (#422)\n* fix: y (#421)\n* again (#422)"
        self.assertEqual(rr.extract_prs(notes), ["#422", "#421"])

    def test_pull_urls(self):
        notes = "https://github.com/deboox/myhome/pull/61 and #62"
        self.assertEqual(rr.extract_prs(notes), ["#61", "#62"])

    def test_no_false_positive_in_words(self):
        self.assertEqual(rr.extract_prs("color #fff, issue#12x"), [])


class AffectsTest(unittest.TestCase):
    def test_known_project_page(self):
        self.assertEqual(
            rr.default_affects("myhome"), ["wiki/pages/projects/myhome.md"]
        )

    def test_unknown_project_empty(self):
        self.assertEqual(rr.default_affects("temi"), [])

    def test_explicit_input_wins(self):
        self.assertEqual(
            rr.default_affects("myhome", "src/a.ts\nsrc/b.ts, docs/c.md"),
            ["src/a.ts", "src/b.ts", "docs/c.md"],
        )


class BuildTextTest(unittest.TestCase):
    def test_summary_within_limit(self):
        self.assertEqual(rr.build_summary("myhome", "v0.7.13"), "myhome v0.7.13 릴리스")
        self.assertLessEqual(len(rr.build_summary("p" * 300, "v1.0.0")), 240)

    def test_rationale_includes_prs_url_and_truncates(self):
        rationale = rr.build_rationale(
            "supabot", "manager-v0.7.24", "변경 사항 " * 200, ["#220", "#208"],
            "https://github.com/deboox/supabot/releases/tag/manager-v0.7.24",
        )
        self.assertLessEqual(len(rationale), 600)
        self.assertIn("#220", rationale)
        self.assertIn("releases/tag/manager-v0.7.24", rationale)

    def test_rationale_without_notes(self):
        rationale = rr.build_rationale("myhome", "v0.7.13", "", [])
        self.assertIn("myhome v0.7.13", rationale)


class ParseMcpPayloadTest(unittest.TestCase):
    def test_json_response(self):
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 2, "result": {"content": [], "isError": False}}
        )
        result = rr.parse_mcp_payload(payload, "application/json", 2)
        self.assertEqual(result, {"content": [], "isError": False})

    def test_sse_response_skips_other_ids(self):
        payload = (
            'event: message\ndata: {"jsonrpc":"2.0","method":"notifications/progress"}\n\n'
            'event: message\ndata: {"jsonrpc":"2.0","id":3,"result":{"ok":true}}\n\n'
        )
        result = rr.parse_mcp_payload(payload, "text/event-stream", 3)
        self.assertEqual(result, {"ok": True})

    def test_sse_no_match_returns_none(self):
        payload = 'data: {"jsonrpc":"2.0","id":9,"result":{}}\n\n'
        self.assertIsNone(rr.parse_mcp_payload(payload, "text/event-stream", 3))

    def test_jsonrpc_error_raises(self):
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "bad topic"}}
        )
        with self.assertRaises(RuntimeError):
            rr.parse_mcp_payload(payload, "application/json", 1)


class ToolResultTest(unittest.TestCase):
    def test_parses_json_text(self):
        result = {
            "isError": False,
            "content": [{"type": "text", "text": '{"results": []}'}],
        }
        self.assertEqual(rr.tool_result_payload(result), (False, {"results": []}))

    def test_plain_text_error(self):
        result = {"isError": True, "content": [{"type": "text", "text": "nope"}]}
        self.assertEqual(rr.tool_result_payload(result), (True, "nope"))


class DuplicateTest(unittest.TestCase):
    def test_finds_same_project_topic(self):
        payload = {
            "results": [
                {"kind": "decision", "id": "MYHOME-016", "project": "myhome",
                 "topic": "release-v0-7-13"},
            ]
        }
        found = rr.find_duplicate(payload, "myhome", "release-v0-7-13")
        self.assertEqual(found["id"], "MYHOME-016")

    def test_ignores_other_project_and_docs(self):
        payload = {
            "results": [
                {"kind": "decision", "project": "deboox", "topic": "release-v0-7-13"},
                {"kind": "doc", "project": "myhome", "topic": "release-v0-7-13"},
            ]
        }
        self.assertIsNone(rr.find_duplicate(payload, "myhome", "release-v0-7-13"))

    def test_empty_results(self):
        self.assertIsNone(rr.find_duplicate({"results": []}, "myhome", "release-v1-0-0"))
        self.assertIsNone(rr.find_duplicate(None, "myhome", "release-v1-0-0"))


class MainGuardTest(unittest.TestCase):
    def run_main(self, env):
        with mock.patch.dict(os.environ, env, clear=True):
            return rr.main()

    def test_empty_token_fails(self):
        code = self.run_main(
            {"WIKI_RELEASE_PROJECT": "myhome", "WIKI_RELEASE_VERSION": "v0.7.13"}
        )
        self.assertEqual(code, 1)

    def test_non_tag_version_skips(self):
        code = self.run_main(
            {"WIKI_RELEASE_PROJECT": "myhome", "WIKI_RELEASE_VERSION": "main",
             "WIKI_RELEASE_TOKEN": "x"}
        )
        self.assertEqual(code, 0)

    def test_empty_project_fails(self):
        code = self.run_main({"WIKI_RELEASE_VERSION": "v0.7.13"})
        self.assertEqual(code, 1)


class TransientErrorTest(unittest.TestCase):
    def test_transient_codes_and_connection_failure(self):
        for message in (
            "MCP HTTP 502 (initialize)",
            "MCP HTTP 503 (tools/call)",
            "MCP HTTP 504 (tools/call)",
            "MCP HTTP 429 (tools/call)",
            "MCP 요청 실패 (initialize): <urlopen error timed out>",
        ):
            self.assertTrue(rr.is_transient_error(RuntimeError(message)), message)

    def test_permanent_errors_not_transient(self):
        for message in (
            "MCP HTTP 401 (initialize)",
            "MCP HTTP 422 (tools/call)",
            "add_decision 오류: project not allowed",
        ):
            self.assertFalse(rr.is_transient_error(RuntimeError(message)), message)


class MainRetryTest(unittest.TestCase):
    def test_retries_after_502_then_records(self):
        failing = mock.Mock()
        failing.initialize.side_effect = RuntimeError("MCP HTTP 502 (initialize)")
        succeeding = mock.Mock()
        succeeding.call_tool.side_effect = [
            (False, {"results": []}),
            (False, {"id": "WIKI-060"}),
        ]
        env = {
            "WIKI_RELEASE_PROJECT": "wiki",
            "WIKI_RELEASE_VERSION": "v0.4.1",
            "WIKI_RELEASE_TOKEN": "x",
            "WIKI_RELEASE_NOTES": "notes (#90)",
        }
        with mock.patch.dict(os.environ, env, clear=True), \
            mock.patch.object(rr, "McpClient", side_effect=[failing, succeeding]), \
            mock.patch.object(rr.time, "sleep") as sleep:
            self.assertEqual(rr.main(), 0)
        sleep.assert_called_once_with(rr.RETRY_DELAYS[0])

    def test_gives_up_after_all_retries(self):
        failing = mock.Mock()
        failing.initialize.side_effect = RuntimeError("MCP HTTP 502 (initialize)")
        env = {
            "WIKI_RELEASE_PROJECT": "wiki",
            "WIKI_RELEASE_VERSION": "v0.4.1",
            "WIKI_RELEASE_TOKEN": "x",
            "WIKI_RELEASE_NOTES": "notes",
        }
        with mock.patch.dict(os.environ, env, clear=True), \
            mock.patch.object(
                rr, "McpClient", side_effect=[failing] * (len(rr.RETRY_DELAYS) + 1)
            ), \
            mock.patch.object(rr.time, "sleep"):
            self.assertEqual(rr.main(), 1)


if __name__ == "__main__":
    unittest.main()
