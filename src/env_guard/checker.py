"""Comparison and --fix logic for env-guard."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .parser import ParsedEnv, parse_env_file


@dataclass
class CheckReport:
    missing: list[str]
    extra: list[str]
    empty: list[str]
    duplicates: list[str]
    invalid_types: dict[str, str] = field(default_factory=dict)

    def has_errors(self, strict: bool = False) -> bool:
        if self.missing or self.invalid_types:
            return True
        if strict and (self.extra or self.empty or self.duplicates):
            return True
        return False


def _matches_type(value: str, kind: str) -> bool:
    if kind == "int":
        return re.fullmatch(r"[+-]?[0-9]+", value) is not None
    if not value or any(ch.isspace() for ch in value):
        return False
    try:
        url = urlsplit(value)
        # Reading the port also checks for non-numeric and out-of-range values.
        _ = url.port
        return bool(url.scheme and url.hostname)
    except ValueError:
        return False


def compare_envs(
    env_parsed: ParsedEnv, example_parsed: ParsedEnv, *, check_types: bool = False
) -> CheckReport:
    """Compare parsed .env against parsed .env.example."""
    env_keys = env_parsed.values
    ex_keys = example_parsed.values

    missing = [k for k in ex_keys if k not in env_keys]
    extra = [k for k in env_keys if k not in ex_keys]
    empty = [k for k, v in env_keys.items() if v == ""]
    duplicates = list(env_parsed.duplicates)

    invalid_types = {}
    if check_types:
        for key, kind in example_parsed.annotations.items():
            if key in env_keys and not _matches_type(env_keys[key], kind):
                invalid_types[key] = kind

    return CheckReport(
        missing=missing,
        extra=extra,
        empty=empty,
        duplicates=duplicates,
        invalid_types=invalid_types,
    )


def fix_env_file(env_path: Path, example_path: Path) -> list[str]:
    """Append missing keys from example_path to env_path without altering existing lines."""
    example_parsed = parse_env_file(example_path)
    if env_path.exists():
        existing_text = env_path.read_text(encoding="utf-8")
        env_parsed = parse_env_file(env_path)
    else:
        existing_text = ""
        env_parsed = ParsedEnv()

    missing = [k for k in example_parsed.values if k not in env_parsed.values]
    if not missing:
        return []

    lines_to_add = [f"{k}={example_parsed.raw_values.get(k, '')}" for k in missing]
    addition = "\n".join(lines_to_add) + "\n"

    if existing_text and not existing_text.endswith("\n"):
        new_text = existing_text + "\n" + addition
    else:
        new_text = existing_text + addition

    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text(new_text, encoding="utf-8")
    return missing
