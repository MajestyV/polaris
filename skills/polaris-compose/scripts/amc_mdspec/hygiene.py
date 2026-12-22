"""Document hygiene checker: emptiness, LF endings, relative links, secrets, Mermaid."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

from . import Finding
from .lex import FenceBlock, LexedDoc

_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "file://", "conversation://", "tel:")

_PRIVATE_KEY_RE = re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----")
_SSH_KEY_PATH_RE = re.compile(r"(?<![A-Za-z0-9_])id_(?:rsa|ed25519|ecdsa|dsa)(?!\.pub\b)(?![A-Za-z0-9_])")
_ASSIGNED_TOKEN_RE = re.compile(
    r"(?i)\b(?:api[_-]?key|access[_-]?token|secret[_-]?key|password|passwd|auth[_-]?token|token)\s*[:=]\s*['\"]?([^\s'\"`<>]{8,})['\"]?"
)
_USER_AT_HOST_RE = re.compile(
    r"(?:\bssh\s+(?:-\S+\s+)*([A-Za-z0-9._-]+@[A-Za-z0-9._-]+)|\b([A-Za-z0-9._-]+@(?:\d{1,3}\.){3}\d{1,3})\b)"
)
_PLACEHOLDER_VALUES = frozenset(
    {
        "your_token",
        "your_api_key",
        "your-token",
        "your-api-key",
        "placeholder",
        "changeme",
        "example_token",
        "xxxxxxxx",
        "redacted",
    }
)


def _is_placeholder_secret(value: str) -> bool:
    low = value.strip().lower()
    if low in _PLACEHOLDER_VALUES:
        return True
    if set(low) <= {"*", "x", ".", "-"}:
        return True
    if low.startswith(("${", "$", "<", "{{")):
        return True
    return False


def _check_mermaid_fence(fence: FenceBlock, *, rel_path: str, findings: list[Finding]) -> None:
    """Emit quote-aware `MERMAID_UNQUOTED_PAREN` warnings for `id[Label (info)]`."""
    for offset, line in enumerate(fence.lines, 1):
        line_no = fence.start_line + offset
        stripped = line.strip()
        if not stripped or stripped.startswith("%%"):
            continue

        in_quotes = False
        i = 0
        n = len(line)
        flagged_line = False

        while i < n and not flagged_line:
            ch = line[i]
            if ch == '"':
                in_quotes = not in_quotes
                i += 1
                continue
            if in_quotes:
                i += 1
                continue

            if ch == "[":
                prev_ch = line[i - 1] if i > 0 else ""
                next_ch = line[i + 1] if i + 1 < n else ""
                if prev_ch == "(" or next_ch in ('"', "[", "/", "\\"):
                    i += 1
                    continue

                j = i + 1
                inner_quotes = False
                inner_chars: list[str] = []
                while j < n:
                    cj = line[j]
                    if cj == '"':
                        inner_quotes = not inner_quotes
                    elif cj == "]" and not inner_quotes:
                        break
                    elif not inner_quotes:
                        inner_chars.append(cj)
                    j += 1

                if j < n and line[j] == "]":
                    unquoted_inner = "".join(inner_chars)
                    if "(" in unquoted_inner or ")" in unquoted_inner:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="warning",
                                rule_id="MERMAID_UNQUOTED_PAREN",
                                message='Mermaid node/subgraph label contains unquoted parentheses; quote it as `id["Label (info)"]`.',
                            )
                        )
                        flagged_line = True
                    i = j + 1
                    continue
            i += 1


def collect_secret_values(lexed: LexedDoc) -> list[str]:
    """Collect sensitive matched values across all lines for cross-rule redaction."""
    secrets: list[str] = []
    for line in lexed.lines:
        for tm in _ASSIGNED_TOKEN_RE.finditer(line):
            val = tm.group(1)
            if not _is_placeholder_secret(val):
                secrets.append(val)
        for um in _USER_AT_HOST_RE.finditer(line):
            for grp in (um.group(1), um.group(2)):
                if grp:
                    secrets.append(grp)
                    if "@" in grp:
                        secrets.append(grp.split("@", 1)[1])
    return sorted(set(s for s in secrets if len(s) >= 6), key=len, reverse=True)


def redact_findings(findings: list[Finding], secret_values: list[str]) -> list[Finding]:
    """Scrub any detected secret values from all finding messages across every checker."""
    if not secret_values:
        return findings
    redacted: list[Finding] = []
    for f in findings:
        msg = f.message
        for sec in secret_values:
            if sec in msg:
                msg = msg.replace(sec, "***")
        if msg != f.message:
            redacted.append(
                Finding(
                    file=f.file,
                    line=f.line,
                    severity=f.severity,
                    rule_id=f.rule_id,
                    message=msg,
                )
            )
        else:
            redacted.append(f)
    return redacted


def check_hygiene(
    lexed: LexedDoc,
    *,
    doc_path: Path,
    rel_path: str,
) -> list[Finding]:
    """Check document emptiness, LF line endings, relative links, secrets, and Mermaid syntax."""
    findings: list[Finding] = []

    if not lexed.raw_text.strip():
        findings.append(
            Finding(
                file=rel_path,
                line=1,
                severity="error",
                rule_id="EMPTY_DOCUMENT",
                message="Markdown document is empty.",
            )
        )

    if lexed.has_crlf:
        findings.append(
            Finding(
                file=rel_path,
                line=1,
                severity="error",
                rule_id="CRLF",
                message="Document contains CR/CRLF (`\\r\\n`) line endings; normalize to Unix LF (`\\n`).",
            )
        )

    for fence in lexed.fences:
        if not fence.is_closed:
            findings.append(
                Finding(
                    file=rel_path,
                    line=fence.start_line,
                    severity="error",
                    rule_id="UNCLOSED_FENCE",
                    message=f"Unclosed fenced code block (`{fence.marker_char * 3}{fence.lang}`) at EOF.",
                )
            )
        elif fence.lang == "mermaid":
            _check_mermaid_fence(fence, rel_path=rel_path, findings=findings)

    base_dir = doc_path.parent
    for pl in lexed.prose_lines:
        for link in pl.links:
            target = link.target.strip()
            if not target or target.startswith("#") or target.lower().startswith(_EXTERNAL_SCHEMES):
                continue
            path_part = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not path_part:
                continue
            resolved = (base_dir / path_part).resolve()
            if not resolved.exists():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=link.line_no,
                        severity="error",
                        rule_id="BROKEN_LINK",
                        message=f"Relative link target `{target}` does not exist.",
                    )
                )

    for idx, line in enumerate(lexed.lines, 1):
        if _PRIVATE_KEY_RE.search(line):
            findings.append(
                Finding(
                    file=rel_path,
                    line=idx,
                    severity="error",
                    rule_id="SECRET_PRIVATE_KEY",
                    message="Potential private key block detected (value redacted: `***`).",
                )
            )
        if _SSH_KEY_PATH_RE.search(line):
            findings.append(
                Finding(
                    file=rel_path,
                    line=idx,
                    severity="error",
                    rule_id="SECRET_SSH_KEY_PATH",
                    message="Potential SSH private key filename detected (value redacted: `***`).",
                )
            )
        for tm in _ASSIGNED_TOKEN_RE.finditer(line):
            if not _is_placeholder_secret(tm.group(1)):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=idx,
                        severity="error",
                        rule_id="SECRET_ASSIGNED_TOKEN",
                        message="Potential hardcoded API key/token/password assignment detected (value redacted: `***`).",
                    )
                )
                break
        if _USER_AT_HOST_RE.search(line):
            findings.append(
                Finding(
                    file=rel_path,
                    line=idx,
                    severity="error",
                    rule_id="SECRET_USER_AT_HOST",
                    message="Potential SSH `user@host` or `user@IP` credential target detected (value redacted: `***`).",
                )
            )

    return findings
