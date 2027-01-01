"""Check changed Firebase site files without printing matched data."""
import html
import re
import subprocess
import sys
from collections import Counter
from urllib.parse import unquote

PATTERNS = {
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
OFFICE = {"staff@gw-church.org", "2106745703", "6623 five palms drive", "6623 five palms dr"}


def findings(source):
    source = html.unescape(unquote(source))
    # Keep attributes and comments, and also inspect visible text split by tags.
    visible = re.sub(r"<[^<>]+>", " ", source)
    result = Counter()
    for view in (source, visible):
        counts = Counter()
        for kind, regex in PATTERNS.items():
            for match in re.finditer(regex, view, re.I):
                value = " ".join(match.group().lower().split())
                if kind == "phone":
                    value = re.sub(r"\D", "", value)[-10:]
                if value not in OFFICE:
                    counts[kind, value] += 1
        result |= counts
    return result


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def scan(base):
    changed = git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=AMT",
                  base, "HEAD", "--", "site/").split(b"\0")
    failed = False
    for number, path in enumerate(filter(None, changed), 1):
        # File names themselves may contain PII. Report an ordinal, never a path.
        def read(ref):
            spec = ref.encode() + b":" + path
            if int(git("cat-file", "-s", spec)) > 5_000_000:
                return None
            data = git("cat-file", "blob", spec)
            if b"\0" in data or data.startswith(b"%PDF"):
                return None
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError:
                return None

        current = read("HEAD")
        if current is None:
            print(f"::warning::Public file #{number} needs manual review (binary or large).")
            continue
        previous = read(base) if git("ls-tree", "-z", base, "--", b":(literal)" + path) else ""
        new = findings(current) - findings(previous or "")
        for kind in sorted({key[0] for key in new}):
            print(f"::error::Changed public file #{number}: possible {kind}. Review privately.")
            failed = True
    return int(failed)


def test():
    for sample, kind in [
        ("<!-- (210) 555-0146 -->", "phone"),
        ('href="tel:+12105550146"', "phone"),
        ("member%40example.org", "email"),
        ("member&#64;example.org", "email"),
        ("123 <b>Example</b> Lane", "street address"),
        ("PO Box 123", "PO box"),
        ("DOB: 01/01/2000", "birth date"),
        ("000-00-0000", "SSN format"),
        ("-----BEGIN RSA PRIVATE KEY-----", "private key"),
    ]:
        if kind not in {k for k, _ in findings(sample)}:
            raise RuntimeError("Detector failed: " + kind)
    if findings("6623 Five Palms Drive, San Antonio, TX 78242 | staff@gw-church.org "
                "tel:+12106745703 (210) 674-5703 | 1 Thessalonians 4:13–18"):
        raise RuntimeError("Unexpected office or verse match")


if __name__ == "__main__":
    if sys.argv[1] == "--test":
        test()
    else:
        sys.exit(scan(sys.argv[1]))
