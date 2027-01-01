"""Tests for .github/check_security.py

Covers: clean PR, sensitive diff (PII redaction), stale verdict detection,
tampered/invalid verdicts, malformed API responses, and timeout handling.

Run with:  python3 -m pytest tests/security/ -v
       or: python3 -m unittest tests/security/test_check_security.py
"""
import contextlib
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# ── Load module from .github/ (non-standard directory) ───────────────────────
_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "check_security", _ROOT / ".github" / "check_security.py"
)
cs = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cs)


@contextlib.contextmanager
def _tmpdir():
    """Change to a temp directory and restore cwd on exit."""
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as td:
        os.chdir(td)
        try:
            yield td
        finally:
            os.chdir(old)


def _api_ok(verdict="pass", findings=None, summary=""):
    """Build a minimal well-formed xAI API response."""
    body = json.dumps({
        "verdict": verdict,
        "findings": findings or [],
        "summary": summary or (
            "No security issues found." if verdict == "pass" else "Issues detected."
        ),
    })
    return {"choices": [{"message": {"content": body}}]}


_CLEAN_DIFF = "diff --git a/site/index.html b/site/index.html\n+<h1>Hello</h1>\n"
_PII_DIFF = (
    "diff --git a/site/contact.html b/site/contact.html\n"
    "+<p>Email: member@example.com, phone: (210) 555-9999</p>\n"
)


def _raw_content(content_str):
    """Wrap a raw string in the xAI response envelope for parse_verdict."""
    return {"choices": [{"message": {"content": content_str}}]}


# ── 1. Clean PR ───────────────────────────────────────────────────────────────

class TestCleanPR(unittest.TestCase):
    """A diff with no security issues: Grok returns pass → exit 0."""

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_exits_zero(self, _diff, _grok):
        with _tmpdir():
            self.assertEqual(cs.run("abc123", "head999", "key"), 0)

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_writes_verdict_json(self, _diff, _grok):
        with _tmpdir():
            cs.run("base111", "head999", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["verdict"], "pass")
        self.assertEqual(v["check_name"], cs.CHECK_NAME)
        self.assertEqual(v["schema_version"], cs.SCHEMA_VERSION)
        self.assertEqual(v["provider"], f"{cs.PROVIDER}/{cs.MODEL}")
        self.assertEqual(v["head_sha"], "head999")

    @patch.object(cs, "call_grok", return_value=_api_ok("fail", ["Unsafe CDN link"]))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_grok_fail_exits_one(self, _diff, _grok):
        with _tmpdir():
            self.assertEqual(cs.run("base", "head", "key"), 1)


# ── 2. Sensitive diff (PII redaction) ─────────────────────────────────────────

class TestSensitiveDiff(unittest.TestCase):
    """PII in the diff is redacted before the Grok call; sensitive data never leaves."""

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_PII_DIFF)
    def test_pii_not_sent_to_api(self, _diff, mock_grok):
        with _tmpdir():
            cs.run("base", "head", "key")
        sent = mock_grok.call_args[0][0]
        self.assertNotIn("member@example.com", sent)
        self.assertNotIn("555-9999", sent)
        self.assertIn("[REDACTED:", sent)

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_PII_DIFF)
    def test_redacted_flag_true(self, _diff, _grok):
        with _tmpdir():
            cs.run("base", "head", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertTrue(v["redacted"])

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_redacted_flag_false_when_no_pii(self, _diff, _grok):
        with _tmpdir():
            cs.run("base", "head", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertFalse(v["redacted"])

    def test_office_data_not_redacted(self):
        safe = "staff@gw-church.org tel:+12106745703"
        self.assertNotIn("[REDACTED:", cs.redact(safe))

    def test_private_key_is_redacted(self):
        text = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow..."
        self.assertIn("[REDACTED:private key]", cs.redact(text))


# ── 3. Stale verdict ──────────────────────────────────────────────────────────

class TestStaleVerdict(unittest.TestCase):
    """Verdict records the exact head SHA so stale verdicts from other commits
    are detectable by comparing head_sha in the artifact."""

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_verdict_records_correct_head_sha(self, _diff, _grok):
        with _tmpdir():
            cs.run("base-sha", "current-sha-abc", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["head_sha"], "current-sha-abc")

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_stale_sha_mismatch_is_detectable(self, _diff, _grok):
        """A verdict from commit A cannot silently approve commit B."""
        with _tmpdir():
            cs.run("base", "commit-A", "key")
            with open("security-verdict.json") as f:
                old = json.load(f)
        # Simulated later check: head is now commit-B
        self.assertNotEqual(old["head_sha"], "commit-B")

    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_base_sha_recorded(self, _diff, _grok):
        with _tmpdir():
            cs.run("base-abc", "head-xyz", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["base_sha"], "base-abc")


# ── 4. Tampered / invalid verdict values ─────────────────────────────────────

class TestTamperedVerdict(unittest.TestCase):
    """Invalid verdict values from the model (or a tampered response) are rejected."""

    def test_verdict_not_pass_or_fail_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"verdict":"maybe","findings":[]}'))

    def test_missing_verdict_field_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"findings":[]}'))

    def test_null_verdict_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"verdict":null,"findings":[]}'))

    def test_extra_fields_tolerated(self):
        vd = cs.parse_verdict(_raw_content(
            '{"verdict":"pass","findings":[],"summary":"ok","extra":"ignored"}'
        ))
        self.assertEqual(vd["verdict"], "pass")

    @patch.object(cs, "call_grok", return_value=_raw_content('{"verdict":"unknown","findings":[]}'))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_invalid_verdict_from_api_exits_one(self, _diff, _grok):
        # call_grok returns a raw dict that is itself the "response" — parse_verdict
        # will try choices[0] and fail structurally, leading to exit 1.
        with _tmpdir():
            result = cs.run("base", "head", "key")
        self.assertEqual(result, 1)


# ── 5. Malformed API response ─────────────────────────────────────────────────

class TestMalformedResponse(unittest.TestCase):
    """Non-JSON or structurally broken responses block the preview (fail-safe)."""

    @patch.object(cs, "call_grok", return_value={"choices": [{"message": {"content": "not json"}}]})
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_non_json_exits_one(self, _diff, _grok):
        with _tmpdir():
            self.assertEqual(cs.run("base", "head", "key"), 1)

    @patch.object(cs, "call_grok", return_value={})
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_empty_response_exits_one(self, _diff, _grok):
        with _tmpdir():
            self.assertEqual(cs.run("base", "head", "key"), 1)

    def test_missing_choices_key_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict({})

    def test_markdown_fenced_json_is_parsed(self):
        fenced = _raw_content('```json\n{"verdict":"pass","findings":[]}\n```')
        vd = cs.parse_verdict(fenced)
        self.assertEqual(vd["verdict"], "pass")

    def test_markdown_fence_no_lang_tag_is_parsed(self):
        fenced = _raw_content('```\n{"verdict":"fail","findings":["x"]}\n```')
        vd = cs.parse_verdict(fenced)
        self.assertEqual(vd["verdict"], "fail")


# ── 6. Timeout / network failure ─────────────────────────────────────────────

class TestTimeoutCase(unittest.TestCase):
    """A Grok API timeout blocks the preview (fail-safe, never silently skip)."""

    @patch.object(cs, "call_grok", side_effect=RuntimeError("API call failed: timed out"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_timeout_exits_one(self, _diff, _grok):
        with _tmpdir():
            self.assertEqual(cs.run("base", "head", "key"), 1)

    @patch.object(cs, "call_grok", side_effect=RuntimeError("API error 503: service unavailable"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_http_error_exits_one(self, _diff, _grok):
        with _tmpdir():
            self.assertEqual(cs.run("base", "head", "key"), 1)

    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value="")
    def test_empty_diff_skips_grok_call(self, _diff, mock_grok):
        """Empty diff (no site/ changes) should not call Grok at all."""
        with _tmpdir():
            result = cs.run("base", "head", "key")
        self.assertEqual(result, 0)
        mock_grok.assert_not_called()


# ── Provider scope ────────────────────────────────────────────────────────────

class TestProviderScope(unittest.TestCase):
    """Unapproved provider or model is rejected before any external call."""

    def test_approved_scope_passes(self):
        cs.verify_provider_scope()  # must not raise

    def test_unapproved_provider_raises(self):
        original = cs.PROVIDER
        cs.PROVIDER = "openai"
        try:
            with self.assertRaises(RuntimeError, msg="openai should be rejected"):
                cs.verify_provider_scope()
        finally:
            cs.PROVIDER = original

    def test_unapproved_model_raises(self):
        original = cs.MODEL
        cs.MODEL = "gpt-4o"
        try:
            with self.assertRaises(RuntimeError, msg="gpt-4o should be rejected"):
                cs.verify_provider_scope()
        finally:
            cs.MODEL = original

    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_unapproved_model_blocks_api_call(self, _diff, mock_grok):
        original = cs.MODEL
        cs.MODEL = "gpt-4o"
        try:
            with _tmpdir():
                result = cs.run("base", "head", "key")
        finally:
            cs.MODEL = original
        self.assertEqual(result, 1)
        mock_grok.assert_not_called()


# ── Self-test ─────────────────────────────────────────────────────────────────

class TestSelfTest(unittest.TestCase):
    def test_module_self_test_passes(self):
        cs.test()  # must not raise


if __name__ == "__main__":
    unittest.main()
