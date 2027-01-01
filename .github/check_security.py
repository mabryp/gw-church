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
_APPROVED_MODELS = frozenset({"grok-3", "grok-3-fast", "grok-2"})

CHECK_NAME = "grok-security-v1"
SCHEMA_VERSION = "1"
TIMEOUT_SECONDS = 30
MAX_DIFF_BYTES = 32_000

# ── PII patterns (mirrored from check_privacy.py for pre-flight redaction) ────
_PATTERNS = {
    "email": r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-z]{2,}\b",
    "phone": r"(?<!\d)(?:\+?1[ .-]*)?\(?[2-9]\d{2}\)?[ .-]*[2-9]\d{2}[ .-]*\d{4}(?!\d)",
    "street address": (r"\b\d{1,6}\s+(?:[a-z0-9.'-]+\s+){1,6}"
                       r"(?:st|street|ave|avenue|rd|road|ln|lane|dr|drive|blvd|boulevard|"
                       r"way|ct|court|pl|place|cir|circle|trail|trl|pkwy|parkway|hwy|highway)\b"),
    "PO box": r"\bp\.?\s*o\.?\s*box\s+\d+\b",
    "SSN format": r"\b\d{3}-\d{2}-\d{4}\b",
    "birth date": r"\b(?:dob|date of birth|birthday)\b[\s:=]+(?:\d|[a-z]+\s+\d)",
    "private key": r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
}
_OFFICE_SAFE = frozenset({
    "staff@gw-church.org", "2106745703",
    "6623 five palms drive", "6623 five palms dr",
})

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
    """Reject unapproved providers or models before any external call."""
    if PROVIDER not in _APPROVED_PROVIDERS:
        raise RuntimeError(
            f"Unapproved provider {PROVIDER!r}. Approved: {sorted(_APPROVED_PROVIDERS)}"
        )
    if MODEL not in _APPROVED_MODELS:
        raise RuntimeError(
            f"Unapproved model {MODEL!r}. Approved: {sorted(_APPROVED_MODELS)}"
        )


def redact(text):
    """Replace PII matches with [REDACTED:kind] before sending to external APIs."""
    result = html.unescape(unquote(text))
    for kind, pattern in _PATTERNS.items():
        def _replace(m, kind=kind):
            val = " ".join(m.group().lower().split())
            if kind == "phone":
                val = re.sub(r"\D", "", val)[-10:]
            return m.group() if val in _OFFICE_SAFE else f"[REDACTED:{kind}]"
        result = re.sub(pattern, _replace, result, flags=re.I)
    return result


def _git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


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
        raise RuntimeError(
            f"API error {e.code}: {e.read().decode('utf-8', errors='replace')[:200]}"
        )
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

    return {
        "verdict": obj["verdict"],
        "findings": [str(f) for f in obj.get("findings", [])],
        "summary": str(obj.get("summary", "")),
    }


def _write_verdict(verdict, head_sha, base_sha, findings, summary, redacted):
    record = {
        "schema_version": SCHEMA_VERSION,
        "check_name": CHECK_NAME,
        "provider": f"{PROVIDER}/{MODEL}",
        "verdict": verdict,
        "head_sha": head_sha,
        "base_sha": base_sha,
        "findings": findings,
        "summary": summary,
        "redacted": redacted,
    }
    with open("security-verdict.json", "w") as fh:
        json.dump(record, fh, indent=2)


def run(base, head_sha, api_key):
    """Full security check pipeline. Returns 0 (pass) or 1 (fail)."""
    try:
        verify_provider_scope()
    except RuntimeError as exc:
        print(f"::error::{exc}")
        return 1

    diff = get_diff(base)
    if not diff.strip():
        print("::notice::No site/ changes detected; security check skipped.")
        _write_verdict("pass", head_sha, base, [], "No site/ changes.", False)
        return 0

    redacted = redact(diff)
    was_redacted = redacted != diff
    chunk = redacted.encode("utf-8")[:MAX_DIFF_BYTES].decode("utf-8", errors="replace")

    try:
        raw = call_grok(chunk, api_key)
    except RuntimeError as exc:
        print(f"::error::Grok call failed: {exc}")
        return 1

    try:
        vd = parse_verdict(raw)
    except ValueError as exc:
        print(f"::error::Malformed security verdict: {exc}")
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
        _head = os.environ.get("PR_HEAD_SHA") or os.environ.get("GITHUB_SHA") or "HEAD"
        _key = os.environ.get("XAI_API_KEY", "")
        if not _key:
            print("::error::XAI_API_KEY is not set; security check cannot run.")
            sys.exit(1)
        sys.exit(run(_base, _head, _key))
