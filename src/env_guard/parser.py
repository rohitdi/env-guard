"""Parser for .env and .env.example files."""

from dataclasses import dataclass, field
from pathlib import Path
import re

_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass
class ParsedEnv:
    values: dict[str, str] = field(default_factory=dict)
    raw_values: dict[str, str] = field(default_factory=dict)
    duplicates: list[str] = field(default_factory=list)
    annotations: dict[str, str] = field(default_factory=dict)


def _split_inline_comment(raw: str) -> tuple[str, str]:
    """Separate an unquoted `# comment` from the right side of a raw value."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or raw[idx - 1].isspace():
                return raw[:idx].rstrip(), raw[idx + 1:].strip()
    return raw.strip(), ""


def _unquote(val: str) -> str:
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        inner = val[1:-1]
        if val[0] == '"':
            inner = (
                inner.replace('\\"', '"')
                .replace("\\n", "\n")
                .replace("\\r", "\r")
                .replace("\\t", "\t")
                .replace("\\\\", "\\")
            )
        return inner
    return val


def _closing_quote(line: str) -> int | None:
    """Find the first unescaped double quote on a physical line."""
    escaped = False
    for i, char in enumerate(line):
        if char == '"' and not escaped:
            return i
        escaped = char == "\\" and not escaped
    return None


def parse_env_text(text: str) -> ParsedEnv:
    """Parse dotenv content, preserving order, tracking duplicates, and handling quotes/exports."""
    parsed = ParsedEnv()
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("export ") or stripped.startswith("export\t"):
            stripped = stripped[6:].lstrip()

        if "=" not in stripped:
            continue

        key_part, val_part = stripped.split("=", 1)
        key = key_part.strip()
        if not _KEY_RE.match(key):
            continue

        value = val_part.lstrip()
        if value.startswith('"') and _closing_quote(value[1:]) is None:
            # Consume continuation lines only when the value has a closing quote.
            for end in range(i, len(lines)):
                closing = _closing_quote(lines[end])
                if closing is not None:
                    tail = lines[end][closing + 1:]
                    if not tail.strip() or (tail[0].isspace() and tail.lstrip().startswith("#")):
                        value = "\n".join([value, *lines[i:end + 1]])
                        i = end + 1
                    break
        cleaned_raw, comment = _split_inline_comment(value.strip())
        parsed.annotations.pop(key, None)
        annotation = re.match(r"@(int|url)(?:\s|$)", comment)
        if annotation:
            parsed.annotations[key] = annotation.group(1)
        decoded = _unquote(cleaned_raw)

        if key in parsed.values and key not in parsed.duplicates:
            parsed.duplicates.append(key)
        parsed.values[key] = decoded
        parsed.raw_values[key] = cleaned_raw

    return parsed


def parse_env_file(path: Path) -> ParsedEnv:
    """Read and parse a dotenv file from disk."""
    return parse_env_text(path.read_text(encoding="utf-8"))
