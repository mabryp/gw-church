"""Tests for .github/check_security.py

Covers: clean PR, sensitive diff (PII redaction), stale verdict detection,
tampered/invalid verdicts, malformed API responses, timeout handling,
oversized diffs, SHA identity binding, deployment gate integration,
full PEM-block redaction, credential patterns, and always-written verdicts.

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


def _raw_content(content_str):
    """Wrap a raw string in the xAI response envelope for parse_verdict."""
    return {"choices": [{"message": {"content": content_str}}]}


_CLEAN_DIFF = "diff --git a/site/index.html b/site/index.html\n+<h1>Hello</h1>\n"
_PII_DIFF = (
    "diff --git a/site/contact.html b/site/contact.html\n"
    "+<p>Email: member@example.com, phone: (210) 555-9999</p>\n"
)

# env that satisfies SHA identity check (GITHUB_SHA empty → check skipped)
# and clears PRIVACY_RESULT so the privacy gate is inactive.
_SAFE_ENV = {"GITHUB_SHA": "", "PRIVACY_RESULT": ""}


# ── 1. Clean PR ───────────────────────────────────────────────────────────────

class TestCleanPR(unittest.TestCase):
    """A diff with no security issues: Grok returns pass → exit 0."""

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_exits_zero(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("abc123", "key"), 0)

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_writes_verdict_json(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base111", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["verdict"], "pass")
        self.assertEqual(v["check_name"], cs.CHECK_NAME)
        self.assertEqual(v["schema_version"], cs.SCHEMA_VERSION)
        self.assertEqual(v["provider"], f"{cs.PROVIDER}/{cs.MODEL}")
        self.assertEqual(v["reviewed_sha"], "head999")

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("fail", ["Unsafe CDN link"]))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_grok_fail_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("base", "key"), 1)


# ── 2. Sensitive diff (PII redaction) ─────────────────────────────────────────

class TestSensitiveDiff(unittest.TestCase):
    """PII in the diff is redacted before the Grok call; sensitive data never leaves."""

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_PII_DIFF)
    def test_pii_not_sent_to_api(self, _diff, mock_grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
        sent = mock_grok.call_args[0][0]
        self.assertNotIn("member@example.com", sent)
        self.assertNotIn("555-9999", sent)
        self.assertIn("[REDACTED:", sent)

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_PII_DIFF)
    def test_redacted_flag_true(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertTrue(v["redacted"])

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_redacted_flag_false_when_no_pii(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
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
    """Verdict records the exact reviewed SHA so stale verdicts are detectable."""

    @patch.object(cs, "_reviewed_sha", return_value="current-sha-abc")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_verdict_records_correct_reviewed_sha(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base-sha", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["reviewed_sha"], "current-sha-abc")

    @patch.object(cs, "_reviewed_sha", return_value="commit-A")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_stale_sha_mismatch_is_detectable(self, _diff, _grok, _sha):
        """A verdict from commit A cannot silently approve commit B."""
        with _tmpdir():
            cs.run("base", "key")
            with open("security-verdict.json") as f:
                old = json.load(f)
        self.assertNotEqual(old["reviewed_sha"], "commit-B")

    @patch.object(cs, "_reviewed_sha", return_value="head-xyz")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_base_sha_recorded(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base-abc", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["base_sha"], "base-abc")


# ── 4. Tampered / invalid verdict values ─────────────────────────────────────

class TestTamperedVerdict(unittest.TestCase):
    """Invalid verdict values from the model (or a tampered response) are rejected."""

    def test_verdict_not_pass_or_fail_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"verdict":"maybe","findings":[],"summary":""}'))

    def test_missing_verdict_field_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"findings":[],"summary":""}'))

    def test_null_verdict_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"verdict":null,"findings":[],"summary":""}'))

    def test_missing_findings_field_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"verdict":"pass","summary":"ok"}'))

    def test_missing_summary_field_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content('{"verdict":"pass","findings":[]}'))

    def test_pass_with_nonempty_findings_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict(_raw_content(
                '{"verdict":"pass","findings":["something odd"],"summary":"all good"}'
            ))

    def test_extra_fields_tolerated(self):
        vd = cs.parse_verdict(_raw_content(
            '{"verdict":"pass","findings":[],"summary":"ok","extra":"ignored"}'
        ))
        self.assertEqual(vd["verdict"], "pass")

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok",
                  return_value=_raw_content('{"verdict":"unknown","findings":[],"summary":""}'))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_invalid_verdict_from_api_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 1)


# ── 5. Malformed API response ─────────────────────────────────────────────────

class TestMalformedResponse(unittest.TestCase):
    """Non-JSON or structurally broken responses block the preview (fail-safe)."""

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok",
                  return_value={"choices": [{"message": {"content": "not json"}}]})
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_non_json_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("base", "key"), 1)

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value={})
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_empty_response_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("base", "key"), 1)

    def test_missing_choices_key_raises(self):
        with self.assertRaises(ValueError):
            cs.parse_verdict({})

    def test_markdown_fenced_json_is_parsed(self):
        fenced = _raw_content(
            '```json\n{"verdict":"pass","findings":[],"summary":"ok"}\n```'
        )
        vd = cs.parse_verdict(fenced)
        self.assertEqual(vd["verdict"], "pass")

    def test_markdown_fence_no_lang_tag_is_parsed(self):
        fenced = _raw_content(
            '```\n{"verdict":"fail","findings":["x"],"summary":"issue found"}\n```'
        )
        vd = cs.parse_verdict(fenced)
        self.assertEqual(vd["verdict"], "fail")


# ── 6. Timeout / network failure ─────────────────────────────────────────────

class TestTimeoutCase(unittest.TestCase):
    """A Grok API timeout blocks the preview (fail-safe, never silently skip)."""

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok",
                  side_effect=RuntimeError("API call failed: timed out"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_timeout_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("base", "key"), 1)

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok",
                  side_effect=RuntimeError("API error 503: service unavailable"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_http_error_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("base", "key"), 1)

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value="")
    def test_empty_diff_skips_grok_call(self, _diff, mock_grok, _sha):
        """Empty diff (no site/ changes) should not call Grok at all."""
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 0)
        mock_grok.assert_not_called()


# ── 7. Provider scope ─────────────────────────────────────────────────────────

class TestProviderScope(unittest.TestCase):
    """Unapproved provider, model, or API endpoint is rejected before any call."""

    def test_approved_scope_passes(self):
        cs.verify_provider_scope()  # must not raise

    def test_unapproved_provider_raises(self):
        original = cs.PROVIDER
        cs.PROVIDER = "openai"
        try:
            with self.assertRaises(RuntimeError):
                cs.verify_provider_scope()
        finally:
            cs.PROVIDER = original

    def test_unapproved_model_raises(self):
        original = cs.MODEL
        cs.MODEL = "gpt-4o"
        try:
            with self.assertRaises(RuntimeError):
                cs.verify_provider_scope()
        finally:
            cs.MODEL = original

    def test_unapproved_endpoint_raises(self):
        original = cs.API_BASE
        cs.API_BASE = "https://api.openai.com/v1"
        try:
            with self.assertRaises(RuntimeError):
                cs.verify_provider_scope()
        finally:
            cs.API_BASE = original

    @patch.object(cs, "_reviewed_sha", return_value="head999")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_unapproved_model_blocks_api_call(self, _diff, mock_grok, _sha):
        original = cs.MODEL
        cs.MODEL = "gpt-4o"
        try:
            with _tmpdir():
                result = cs.run("base", "key")
        finally:
            cs.MODEL = original
        self.assertEqual(result, 1)
        mock_grok.assert_not_called()


# ── 8. SHA identity binding ───────────────────────────────────────────────────

class TestSHAIdentity(unittest.TestCase):
    """git HEAD must match GITHUB_SHA; a mismatch blocks the preview."""

    @patch.object(cs, "_reviewed_sha", return_value="sha-from-git")
    @patch.dict(os.environ, {"GITHUB_SHA": "sha-from-ci", "PRIVACY_RESULT": ""})
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_sha_mismatch_exits_one(self, _diff, mock_grok, _sha):
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 1)
        mock_grok.assert_not_called()

    @patch.object(cs, "_reviewed_sha", return_value="sha-from-git")
    @patch.dict(os.environ, {"GITHUB_SHA": "sha-from-ci", "PRIVACY_RESULT": ""})
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_sha_mismatch_writes_fail_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["verdict"], "fail")

    @patch.object(cs, "_reviewed_sha", return_value="sha-match")
    @patch.dict(os.environ, {"GITHUB_SHA": "sha-match", "PRIVACY_RESULT": ""})
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_sha_match_proceeds(self, _diff, _grok, _sha):
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 0)

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, {"GITHUB_SHA": "", "PRIVACY_RESULT": ""})
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_no_github_sha_env_skips_check(self, _diff, _grok, _sha):
        """GITHUB_SHA unset means no identity check (local dev)."""
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 0)


# ── 9. Redact diff ────────────────────────────────────────────────────────────

class TestRedactDiff(unittest.TestCase):
    """redact_diff handles PEM blocks, diff prefixes, and credential patterns."""

    def test_pem_full_block_redacted(self):
        diff = (
            "diff --git a/site/x.html b/site/x.html\n"
            "+-----BEGIN RSA PRIVATE KEY-----\n"
            "+MIIEowIBAAKCAQEA0123456789abcdef\n"
            "+-----END RSA PRIVATE KEY-----\n"
        )
        result = cs.redact_diff(diff)
        self.assertNotIn("BEGIN RSA PRIVATE KEY", result)
        self.assertNotIn("MIIEowIBAAKCAQEA", result)
        self.assertNotIn("END RSA PRIVATE KEY", result)
        self.assertIn("[REDACTED:private key]", result)

    def test_pem_marker_appears_once(self):
        diff = (
            "diff --git a/site/x.html b/site/x.html\n"
            "+-----BEGIN RSA PRIVATE KEY-----\n"
            "+line1\n"
            "+line2\n"
            "+-----END RSA PRIVATE KEY-----\n"
        )
        result = cs.redact_diff(diff)
        self.assertEqual(result.count("[REDACTED:private key]"), 1)

    def test_diff_prefix_preserved_on_redacted_line(self):
        diff = (
            "diff --git a/site/x.html b/site/x.html\n"
            "+-----BEGIN RSA PRIVATE KEY-----\n"
            "+body\n"
            "+-----END RSA PRIVATE KEY-----\n"
        )
        result = cs.redact_diff(diff)
        self.assertIn("+[REDACTED:private key]", result)

    def test_email_in_diff_line_redacted(self):
        diff = "diff --git a/site/x.html b/site/x.html\n+<p>Email: user@example.com</p>\n"
        result = cs.redact_diff(diff)
        self.assertNotIn("user@example.com", result)
        self.assertIn("[REDACTED:email]", result)

    def test_diff_prefix_preserved_for_regular_line(self):
        diff = "diff --git a/site/x.html b/site/x.html\n+<h1>Hello</h1>\n"
        result = cs.redact_diff(diff)
        self.assertIn("+<h1>Hello</h1>", result)

    def test_hunk_header_passes_through(self):
        diff = "@@ -1,3 +1,4 @@ section\n+<p>hi</p>\n"
        result = cs.redact_diff(diff)
        self.assertIn("@@ -1,3 +1,4 @@", result)

    def test_credential_pattern_redacted(self):
        diff = "diff --git a/site/x.html b/site/x.html\n+api_key=supersecretapikey12345678\n"
        result = cs.redact_diff(diff)
        self.assertNotIn("supersecretapikey12345678", result)
        self.assertIn("[REDACTED:api credential]", result)

    def test_birth_date_value_redacted(self):
        diff = "diff --git a/site/x.html b/site/x.html\n+<p>DOB: 01/01/2000</p>\n"
        result = cs.redact_diff(diff)
        self.assertNotIn("01/01/2000", result)
        self.assertIn("[REDACTED:birth date]", result)

    def test_truncated_pem_block_still_redacted(self):
        """A PEM block with no END marker (truncated diff) emits a placeholder."""
        diff = (
            "diff --git a/site/x.html b/site/x.html\n"
            "+-----BEGIN RSA PRIVATE KEY-----\n"
            "+MIIEowIBAAKCAQEA0123456789abcdef\n"
        )
        result = cs.redact_diff(diff)
        self.assertNotIn("BEGIN RSA PRIVATE KEY", result)
        self.assertIn("[REDACTED:private key]", result)


# ── 10. Deployment gate ───────────────────────────────────────────────────────

class TestDeploymentGate(unittest.TestCase):
    """Explicit gate: both privacy and security must pass before preview deploys."""

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, {"GITHUB_SHA": "", "PRIVACY_RESULT": "failure"})
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_privacy_failure_blocks_grok_call(self, _diff, mock_grok, _sha):
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 1)
        mock_grok.assert_not_called()

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, {"GITHUB_SHA": "", "PRIVACY_RESULT": "failure"})
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_privacy_failure_writes_fail_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["verdict"], "fail")

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, {"GITHUB_SHA": "", "PRIVACY_RESULT": "success"})
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_privacy_success_allows_grok_call(self, _diff, mock_grok, _sha):
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 0)
        mock_grok.assert_called_once()

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_no_api_key_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            result = cs.run("base", "")
        self.assertEqual(result, 1)
        _grok.assert_not_called()

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_no_api_key_writes_unavailable_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["verdict"], "unavailable")

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_pass_verdict_exits_zero(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("base", "key"), 0)

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("fail", ["Bad CDN"]))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_fail_verdict_exits_one(self, _diff, _grok, _sha):
        with _tmpdir():
            self.assertEqual(cs.run("base", "key"), 1)


# ── 11. Oversized diff ────────────────────────────────────────────────────────

class TestOversizedDiff(unittest.TestCase):
    """A diff that exceeds MAX_DIFF_BYTES after redaction must fail closed."""

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff",
                  return_value="+<p>" + "x" * (cs.MAX_DIFF_BYTES + 1) + "</p>\n")
    def test_oversized_diff_exits_one(self, _diff, mock_grok, _sha):
        with _tmpdir():
            result = cs.run("base", "key")
        self.assertEqual(result, 1)
        mock_grok.assert_not_called()

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff",
                  return_value="+<p>" + "x" * (cs.MAX_DIFF_BYTES + 1) + "</p>\n")
    def test_oversized_diff_writes_fail_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            with open("security-verdict.json") as f:
                v = json.load(f)
        self.assertEqual(v["verdict"], "fail")

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok", return_value=_api_ok("pass"))
    @patch.object(cs, "get_diff",
                  return_value="+" + "x" * (cs.MAX_DIFF_BYTES - 2) + "\n")
    def test_diff_under_limit_passes_to_grok(self, _diff, mock_grok, _sha):
        # Exactly MAX_DIFF_BYTES bytes (prefix + content + newline = 32000).
        with _tmpdir():
            cs.run("base", "key")
        mock_grok.assert_called_once()


# ── 12. Sensitive content in Grok response ────────────────────────────────────

class TestSensitiveResponse(unittest.TestCase):
    """Sensitive content returned by Grok is sanitized before writing."""

    def test_email_in_finding_is_sanitized(self):
        body = json.dumps({
            "verdict": "fail",
            "findings": ["Leaked email address: admin@secret.internal"],
            "summary": "PII found.",
        })
        vd = cs.parse_verdict({"choices": [{"message": {"content": body}}]})
        self.assertNotIn("admin@secret.internal", vd["findings"][0])
        self.assertIn("[REDACTED:", vd["findings"][0])

    def test_email_in_summary_is_sanitized(self):
        body = json.dumps({
            "verdict": "fail",
            "findings": [],
            "summary": "Email user@example.com is exposed.",
        })
        # pass+findings contradiction doesn't apply here since findings is empty
        # but verdict is fail, so no contradiction
        vd = cs.parse_verdict({"choices": [{"message": {"content": body}}]})
        self.assertNotIn("user@example.com", vd["summary"])
        self.assertIn("[REDACTED:", vd["summary"])

    def test_finding_truncated_to_max_len(self):
        long_finding = "x" * 300
        body = json.dumps({
            "verdict": "fail",
            "findings": [long_finding],
            "summary": "Issues.",
        })
        vd = cs.parse_verdict({"choices": [{"message": {"content": body}}]})
        self.assertLessEqual(len(vd["findings"][0]), 200)


# ── 13. Verdict always written ────────────────────────────────────────────────

class TestVerdictAlwaysWritten(unittest.TestCase):
    """Every exit path writes security-verdict.json."""

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok",
                  side_effect=RuntimeError("API call failed: timed out"))
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_timeout_writes_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            self.assertTrue(os.path.exists("security-verdict.json"))

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok",
                  return_value={"choices": [{"message": {"content": "not json"}}]})
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_malformed_response_writes_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            self.assertTrue(os.path.exists("security-verdict.json"))

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff",
                  return_value="+<p>" + "x" * (cs.MAX_DIFF_BYTES + 1) + "</p>\n")
    def test_oversized_diff_writes_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            self.assertTrue(os.path.exists("security-verdict.json"))

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, _SAFE_ENV)
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_no_api_key_writes_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "")
            self.assertTrue(os.path.exists("security-verdict.json"))

    @patch.object(cs, "_reviewed_sha", return_value="sha-from-git")
    @patch.dict(os.environ, {"GITHUB_SHA": "sha-from-ci", "PRIVACY_RESULT": ""})
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_sha_mismatch_writes_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            self.assertTrue(os.path.exists("security-verdict.json"))

    @patch.object(cs, "_reviewed_sha", return_value="sha-x")
    @patch.dict(os.environ, {"GITHUB_SHA": "", "PRIVACY_RESULT": "failure"})
    @patch.object(cs, "call_grok")
    @patch.object(cs, "get_diff", return_value=_CLEAN_DIFF)
    def test_privacy_fail_writes_verdict(self, _diff, _grok, _sha):
        with _tmpdir():
            cs.run("base", "key")
            self.assertTrue(os.path.exists("security-verdict.json"))


# ── 14. Self-test ─────────────────────────────────────────────────────────────

class TestSelfTest(unittest.TestCase):
    def test_module_self_test_passes(self):
        cs.test()  # must not raise


if __name__ == "__main__":
    unittest.main()
