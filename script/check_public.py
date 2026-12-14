"""Check files bound for the public repository for personal data and private material.

Usage:
    python script/check_public.py            # tracked and untracked (not ignored) files
    python script/check_public.py --staged   # staged content only (used by the pre-commit hook)
    python script/check_public.py PATH ...   # the given files

Built-in rules catch VINs, mainland phone numbers, mainland coordinates, JWTs,
bearer tokens and private keys. If `local/public-check-terms.txt` exists (it is
in the private companion repository), its terms are checked too; that file is
not available in CI.

Terms are case-insensitive substrings; a `word:` prefix matches the term only
when it is not part of a longer word or number.

A line containing `public-check: allow` is skipped. Exit status 1 means findings.
"""
from __future__ import annotations

import argparse
import fnmatch
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TERMS_FILE = ROOT / "local" / "public-check-terms.txt"
ALLOW_PRAGMA = "public-check: allow"
MAX_BYTES = 2_000_000

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("vin", re.compile(r"\b(?:LVY|LYV|LVX|YV1|YV4|YV2|YV3)[A-HJ-NPR-Z0-9]{14}\b")),
    ("phone", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("latitude", re.compile(r"(?<![\d.])(?:1[89]|[2-4]\d|5[0-3])\.\d{5,}(?!\d)")),
    ("longitude", re.compile(r"(?<![\d.])(?:7[3-9]|[89]\d|1[0-3]\d)\.\d{5,}(?!\d)")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("bearer", re.compile(r"Bearer\s+[A-Za-z0-9._~+/-]{20,}")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

# Obvious placeholders that are fine to publish.
PLACEHOLDERS = {
    "vin": lambda s: "TEST" in s or "0000000" in s,
    "phone": lambda s: s in {"13800138000", "13900139000"},
}


def term_pattern(entry: str) -> re.Pattern[str]:
    if entry.startswith("word:"):
        word = re.escape(entry[5:].strip().lower())
        return re.compile(rf"(?<![0-9a-z_]){word}(?![0-9a-z_])")
    return re.compile(re.escape(entry.lower()))


def load_terms() -> tuple[list[re.Pattern[str]], list[str]]:
    """Return (term patterns, excluded path globs) from the private terms file, if present."""
    if not TERMS_FILE.is_file():
        return [], []
    terms: list[re.Pattern[str]] = []
    excludes: list[str] = []
    for raw in TERMS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("exclude-path:"):
            excludes.append(line.split(":", 1)[1].strip())
        else:
            terms.append(term_pattern(line))
    return terms, excludes


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout


def candidate_files(staged: bool, paths: list[str]) -> list[str]:
    if paths:
        return paths
    if staged:
        out = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR")
    else:
        out = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return [p for p in out.split("\0") if p]


def read(path: str, staged: bool) -> str | None:
    if staged:
        data = subprocess.run(
            ["git", "show", f":{path}"], cwd=ROOT, check=True, capture_output=True
        ).stdout
    else:
        file = ROOT / path
        if not file.is_file() or file.stat().st_size > MAX_BYTES:
            return None
        data = file.read_bytes()
    if b"\0" in data[:8192]:
        return None  # binary
    return data.decode("utf-8", errors="replace")


def mask(text: str) -> str:
    return text[:3] + "…" if len(text) > 3 else "…"


def check(path: str, text: str, terms: list[re.Pattern[str]], term_excludes: list[str]) -> list[str]:
    findings = []
    use_terms = terms and not any(fnmatch.fnmatch(path, g) for g in term_excludes)
    for number, line in enumerate(text.splitlines(), 1):
        if ALLOW_PRAGMA in line:
            continue
        for name, pattern in RULES:
            for match in pattern.finditer(line):
                value = match.group(0)
                if PLACEHOLDERS.get(name, lambda _: False)(value):
                    continue
                findings.append(f"{path}:{number}: [{name}] {mask(value)}")
        if use_terms:
            lowered = line.lower()
            for term in terms:
                match = term.search(lowered)
                if match:
                    findings.append(f"{path}:{number}: [private-term] {mask(match.group(0))}")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--staged", action="store_true", help="check staged content only")
    parser.add_argument("paths", nargs="*", help="files to check instead of the repository")
    args = parser.parse_args()

    terms, term_excludes = load_terms()
    findings: list[str] = []
    files = candidate_files(args.staged, args.paths)
    for path in files:
        text = read(path, args.staged)
        if text is not None:
            findings.extend(check(path.replace("\\", "/"), text, terms, term_excludes))

    scope = "private terms + built-in rules" if terms else "built-in rules only (no private terms file)"
    if findings:
        print("\n".join(findings))
        print(f"\npublic check: {len(findings)} finding(s) in {len(files)} file(s) [{scope}]", file=sys.stderr)
        print(f"Remove them, or mark an intended placeholder line with '{ALLOW_PRAGMA}'.", file=sys.stderr)
        return 1
    print(f"public check: OK, {len(files)} file(s) [{scope}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
