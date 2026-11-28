# app/ingestion/codebase/secrets.py
# CODEBASE-FEATURE (Stage 12, S6 + S18): replace secret-looking text with [REDACTED] BEFORE a file is chunked.
"""
Why: the policy already refuses files NAMED like secrets (.env, *.pem), but a key can sit inside any source file
(`API_KEY = "sk-..."` in config.py). Once chunked it would be stored in Qdrant, shown in citations and sent to the LLM.
So we cut the secret out of the text, and nothing downstream ever sees it.

What it catches (well-known shapes only; it is a safety net, not a guarantee):
  * PEM private key blocks            * AWS access key ids (AKIA...)      * GitHub tokens (ghp_...)
  * OpenAI/Anthropic style sk-... keys * Google API keys (AIza...)         * Slack tokens (xox?-...)
  * `password|secret|token|api_key = "long value"` assignments (only the VALUE is replaced)

S18 (ReDoS): every pattern is simple and anchored on a literal prefix, repetition counts are bounded, and a line longer
than MAX_SCAN_LINE is not scanned at all (the zip loader already rejects such "minified" files).
Line numbers never change: a multi-line key block is replaced by the same number of lines.
"""

import re

MAX_SCAN_LINE = 4000
REDACTED = "[REDACTED]"

_LINE_PATTERNS = [
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,255}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,200}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,200}"),
]
# keep the name and the quotes, replace only the value
_ASSIGNMENT = re.compile(
    r"""(?i)(\b(?:api[_-]?key|secret(?:[_-]?key)?|access[_-]?token|auth[_-]?token|password|passwd)\b\s{0,3}[:=]\s{0,3}["'])([^"'\s]{8,200})(["'])"""
)
_PEM = re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----[\s\S]{0,8000}?-----END [A-Z ]{0,30}PRIVATE KEY-----")


def _pem(match: re.Match) -> str:
    return REDACTED + "\n" * match.group().count("\n")          # same number of lines, so citations stay on target


def redact_secrets(text: str) -> tuple[str, int]:
    """(text with secrets replaced, how many were replaced)."""
    count = 0

    def sub(pattern, repl, line):
        nonlocal count
        line, n = pattern.subn(repl, line)
        count += n
        return line

    text, n = _PEM.subn(_pem, text)
    count += n
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if len(line) > MAX_SCAN_LINE:
            continue
        for pattern in _LINE_PATTERNS:
            line = sub(pattern, REDACTED, line)
        line = sub(_ASSIGNMENT, lambda m: m.group(1) + REDACTED + m.group(3), line)
        lines[i] = line
    return "\n".join(lines), count
