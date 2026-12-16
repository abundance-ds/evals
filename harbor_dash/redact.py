"""Best-effort filtering for common credential formats in rendered text."""

import re

SECRET = re.compile(
    r"(?i)api[_.-]?key|secret|password|passwd|authorization|access[_.-]?key|"
    r"token(?!s)|credentials?|cookie|private[_.-]?key|^env$"
)
_CREDENTIAL = re.compile(
    r"(?i)\b(?:sk-[a-z0-9_-]{10,}|AIza[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9_]{12,}|"
    r"github_pat_[a-z0-9_]{12,}|(?:AKIA|ASIA)[A-Z0-9]{16}|xox[baprs]-[a-z0-9-]{10,})"
    r"|\bbearer\s+[^\s'\"]+|(?<=://)[^/\s@]+@"
)
_ASSIGNMENT = re.compile(
    r"""(?i)(?:api[_.-]?key|secret|password|passwd|authorization|access[_.-]?key|"""
    r"""token|credentials?|cookie|private[_.-]?key)['"]?[ \t]*(?:[:=]|[ \t])[ \t]*[^\r\n]*"""
)
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_LOCAL_PATH = re.compile(r"""(?<![\w:/])(?:file:/+|(?:~|\.{1,2})?/|[A-Za-z]:[\\/]|\\\\)[^\s"'<>]+""")


def redact(text: str) -> str:
    text = _ANSI.sub("", text)
    if "PRIVATE KEY-----" in text:
        return "[private key material omitted]"
    return _ASSIGNMENT.sub("[redacted]", _CREDENTIAL.sub("[redacted]", text))


def description(value, limit=4096):
    """Bounded display prose, with credentials and local paths removed."""
    if isinstance(value, str) and value.strip():
        text = redact(value.strip()[: limit + 256])
        return _LOCAL_PATH.sub("[path]", text)[:limit]
