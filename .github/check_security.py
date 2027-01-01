"""Grok security verdict for PR changes to site/.

Emits security-verdict.json with a stable schema for auditing.
Privacy patterns are applied to the diff before any external call so
personal contact details are never sent to the model.
"""
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import unquote

# ── Approved provider ─────────────────────────────────────────────────────────
PROVIDER = "xai"
API_BASE = "https://api.x.ai/v1"
MODEL = "grok-3"
_APPROVED_PROVIDERS = frozenset({"xai"})
_APPROVED_MODELS = frozenset({"grok-3"})
_PROVIDER_ENDPOINTS = {"xai": "api.x.ai"}

CHECK_NAME = "grok-security-v1"
SCHEMA_VERSION = "1"
TIMEOUT_SECONDS = 30
MAX_DIFF_BYTES = 32_000

# ── PII patterns ──────────────────────────────────────────────────────────────
_PATTERNS = {
    "email": r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-z]{2,}\b",
    "phone": r"(?<!\d)(?:\+?1[ .-]*)?\(?[2-9]\d{2}\)?[ .-]*[2-9]\d{2}[ .-]*\d{4}(?!\d)",
    "street address": (r"\b\d{1,6}\s+(?:[a-z0-9.'-]+\s+){1,6}"
                       r"(?:st|street|ave|avenue|rd|road|ln|lane|dr|drive|blvd|boulevard|"
                       r"way|ct|court|pl|place|cir|circle|trail|trl|pkwy|parkway|hwy|highway)\b"),
    "PO box": r"\bp\.?\s*o\.?\s*box\s+\d+\b",
    "SSN format": r"\b\d{3}-\d{2}-\d{4}\b",
    "birth date": r"\b(?:dob|date of birth|birthday)\b[\s:=]+[^\n\r]{1,20}",
    "private key": r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
    "api credential": r"(?:api[_-]?key|api[_-]?secret|client[_-]?secret)\s*[=:]\s*[A-Za-z0-9+/=_-]{16,}",
    "auth token": r"(?:bearer|authorization)\s+[A-Za-z0-9+/=_.\\-]{20,}",
}
_OFFICE_SAFE = frozenset({
    "staff@gw-church.org", "2106745703",
    "6623 five palms drive", "6623 five palms dr",
})

# Compiled regexes for stateful PEM-block detection across diff lines.
_PEM_BEGIN = re.compile(r"-----BEGIN [A-Z0-9][A-Z0-9 ]*-----")
_PEM_END = re.compile(r"-----END [A-Z0-9][A-Z0-9 ]*-----")

_PROMPT = (
    "You are a security reviewer for a public church website. "
    "Review the git diff below for: hardcoded secrets or API keys, "
    "unsafe third-party script includes (CDN links that could be compromised), "
    "XSS vulnerabilities, exposed internal data (database IDs, user data), "
    "insecure iframes from untrusted domains, or any other security concern.\n"
    "Respond ONLY with a JSON object:\n"
    '  {"verdict":"pass"|"fail","findings":["..."],"summary":"one sentence"}\n'
    'If no issues: {"verdict":"pass","findings":[],"summary":"No security issues found."}\n\n'
    "DIFF:\n"
)


def verify_provider_scope():
    """Reject unapproved providers, models, or API endpoint domains."""
    if PROVIDER not in _APPROVED_PROVIDERS:
        raise RuntimeError(
            f"Unapproved provider {PROVIDER!r}. Approved: {sorted(_APPROVED_PROVIDERS)}"
        )
    if MODEL not in _APPROVED_MODELS:
        raise RuntimeError(
            f"Unapproved model {MODEL!r}. Approved: {sorted(_APPROVED_MODELS)}"
        )
    expected_domain = _PROVIDER_ENDPOINTS.get(PROVIDER)
    if expected_domain and expected_domain not in API_BASE:
        raise RuntimeError(
            f"API_BASE {API_BASE!r} does not match expected domain "
            f"{expected_domain!r} for provider {PROVIDER!r}"
        )


def _sanitize_external(text, max_len=200):
    """Redact PII and truncate text sourced from an external API before writing."""
    return redact(str(text))[:max_len]


def redact(text):
    """Replace PII matches with [REDACTED:kind] (plain text, not diff)."""
    result = html.unescape(unquote(text))
    for kind, pattern in _PATTERNS.items():
        def _replace(m, kind=kind):
            val = " ".join(m.group().lower().split())
            if kind == "phone":
                val = re.sub(r"\D", "", val)[-10:]
            return m.group() if val in _OFFICE_SAFE else f"[REDACTED:{kind}]"
        result = re.sub(pattern, _replace, result, flags=re.I)
    return result


def redact_diff(diff_text):
    """Redact PII from a git diff, including full multi-line PEM blocks.

    Strips the diff line prefix (+/-/space) before redacting content, then
    re-attaches the prefix. PEM blocks spanning multiple lines are replaced
    with a single [REDACTED:private key] marker.
    """
    lines = diff_text.splitlines(keepends=True)
    result = []
    in_pem = False
    pem_prefix = ""

    for line in lines:
        if line and line[0] in ('+', '-', ' '):
            prefix = line[0]
            content = line[1:]
        elif line.startswith('\\'):
            result.append(line)
            continue
        else:
            # Hunk headers and diff metadata pass through unchanged.
            result.append(line)
            continue

        if in_pem:
            if _PEM_END.search(content):
                in_pem = False
                result.append(pem_prefix + "[REDACTED:private key]\n")
            # All lines inside a PEM block are dropped and replaced by the marker above.
            continue

        if _PEM_BEGIN.search(content):
            in_pem = True
            pem_prefix = prefix
            continue

        result.append(prefix + redact(content))

    # PEM block opened but never closed (truncated diff).
    if in_pem:
        result.append(pem_prefix + "[REDACTED:private key]\n")

    return "".join(result)


def _git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def _reviewed_sha():
    """Return the exact commit SHA currently checked out."""
    return _git("rev-parse", "HEAD").decode().strip()


def get_diff(base):
    return _git("diff", base, "HEAD", "--", "site/").decode("utf-8", errors="replace")


def call_grok(diff_text, api_key):
    payload = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": _PROMPT + diff_text}],
        "temperature": 0,
        "max_tokens": 1024,
    }).encode()
    req = urllib.request.Request(
        f"{API_BASE}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"API error {e.code}")
    except (TimeoutError, OSError, urllib.error.URLError) as e:
        raise RuntimeError(f"API call failed: {e}")


def parse_verdict(api_response):
    """Extract and validate the verdict JSON from a Grok API response."""
    try:
        content = api_response["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(f"Malformed API response structure: {exc}") from exc

    # Strip optional markdown code fence that some models add.
    if content.startswith("```"):
        lines = content.splitlines()
        inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
        content = "\n".join(inner)

    try:
        obj = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Non-JSON model response: {exc}") from exc

    if obj.get("verdict") not in ("pass", "fail"):
        raise ValueError(f"Invalid verdict value: {obj.get('verdict')!r}")
    if "findings" not in obj:
        raise ValueError("Missing required field: findings")
    if "summary" not in obj:
        raise ValueError("Missing required field: summary")
    if not isinstance(obj["findings"], list):
        raise ValueError(f"'findings' must be a list, got {type(obj['findings']).__name__}")
    if obj["verdict"] == "pass" and obj["findings"]:
        raise ValueError("Contradictory verdict: 'pass' with non-empty findings list")

    return {
        "verdict": obj["verdict"],
        "findings": [_sanitize_external(f) for f in obj["findings"]],
        "summary": _sanitize_external(obj.get("summary", "")),
    }


def _write_verdict(verdict, reviewed_sha, base_sha, findings, summary, redacted):
    record = {
        "schema_version": SCHEMA_VERSION,
        "check_name": CHECK_NAME,
        "provider": f"{PROVIDER}/{MODEL}",
        "verdict": verdict,
        "reviewed_sha": reviewed_sha,
        "base_sha": base_sha,
        "findings": findings,
        "summary": summary,
        "redacted": redacted,
    }
    with open("security-verdict.json", "w") as fh:
        json.dump(record, fh, indent=2)


def run(base, api_key):
    """Full security check pipeline. Returns 0 (pass) or 1 (fail)."""
    github_sha = os.environ.get("GITHUB_SHA", "")
    privacy_result = os.environ.get("PRIVACY_RESULT", "")

    try:
        head_sha = _reviewed_sha()
    except Exception as exc:
        print(f"::error::Could not determine reviewed SHA: {exc}")
        _write_verdict("fail", "unknown", base, [],
                       "Could not determine reviewed SHA.", False)
        return 1

    # Bind verdict to the exact SHA that GitHub reports for this run.
    if github_sha and head_sha != github_sha:
        print("::error::SHA mismatch: git HEAD is not the expected commit.")
        _write_verdict("fail", head_sha, base, [],
                       "SHA mismatch: reviewed commit does not match reported SHA.", False)
        return 1

    try:
        verify_provider_scope()
    except RuntimeError as exc:
        print(f"::error::{exc}")
        _write_verdict("fail", head_sha, base, [], str(exc), False)
        return 1

    # If the privacy job did not pass, skip the external call entirely.
    if privacy_result and privacy_result != "success":
        msg = (f"Privacy check did not pass ({privacy_result!r}); "
               "skipping external API call.")
        print(f"::error::{msg}")
        _write_verdict("fail", head_sha, base, [], msg, False)
        return 1

    if not api_key:
        msg = "XAI_API_KEY is not set; security check cannot run."
        print(f"::error::{msg}")
        _write_verdict("unavailable", head_sha, base, [], msg, False)
        return 1

    diff = get_diff(base)
    if not diff.strip():
        print("::notice::No site/ changes detected; security check skipped.")
        _write_verdict("pass", head_sha, base, [], "No site/ changes.", False)
        return 0

    redacted = redact_diff(diff)
    was_redacted = redacted != diff

    encoded = redacted.encode("utf-8")
    if len(encoded) > MAX_DIFF_BYTES:
        msg = (f"Diff exceeds {MAX_DIFF_BYTES} bytes after redaction; "
               "refusing to truncate.")
        print(f"::error::{msg}")
        _write_verdict("fail", head_sha, base, [], msg, was_redacted)
        return 1

    chunk = encoded.decode("utf-8", errors="replace")

    try:
        raw = call_grok(chunk, api_key)
    except RuntimeError as exc:
        print(f"::error::Grok call failed: {exc}")
        _write_verdict("fail", head_sha, base, [],
                       f"Grok call failed: {exc}", was_redacted)
        return 1

    try:
        vd = parse_verdict(raw)
    except ValueError as exc:
        print(f"::error::Malformed security verdict: {exc}")
        _write_verdict("fail", head_sha, base, [],
                       f"Malformed verdict: {exc}", was_redacted)
        return 1

    for finding in vd["findings"]:
        print(f"::error::{finding}")

    if vd["verdict"] == "pass":
        print(f"::notice::Security check passed. {vd['summary']}")
    else:
        print(f"::error::Security check failed. {vd['summary']}")

    _write_verdict(
        vd["verdict"], head_sha, base, vd["findings"], vd["summary"], was_redacted
    )
    return 0 if vd["verdict"] == "pass" else 1


def test():
    """Validate redaction patterns and provider scope before live use."""
    verify_provider_scope()

    for sample, kind in [
        ("contact@example.com", "email"),
        ("(210) 555-0146", "phone"),
        ("-----BEGIN RSA PRIVATE KEY-----", "private key"),
        ("123 Oak Street", "street address"),
        ("P.O. Box 999", "PO box"),
        ("DOB: 01/01/2000", "birth date"),
        ("000-00-0000", "SSN format"),
    ]:
        result = redact(sample)
        if "[REDACTED:" not in result:
            raise RuntimeError(f"Redaction failed for {kind!r}: got {result!r}")

    # Office data must not be redacted.
    for safe in ("staff@gw-church.org", "tel:+12106745703 (210) 674-5703"):
        result = redact(safe)
        if "[REDACTED:" in result and "staff@gw-church.org" not in result:
            raise RuntimeError(f"Office data incorrectly redacted: {result!r}")

    print("check_security self-test passed.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test()
    else:
        _base = sys.argv[1] if len(sys.argv) > 1 else ""
        if not _base:
            print("Usage: check_security.py <base-sha>", file=sys.stderr)
            sys.exit(2)
        _key = os.environ.get("XAI_API_KEY", "")
        sys.exit(run(_base, _key))
