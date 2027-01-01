"""Tests for env-guard."""

import json
from pathlib import Path

from env_guard.checker import compare_envs, fix_env_file
from env_guard.cli import main
from env_guard.parser import parse_env_text


def test_parser_handles_comments_quotes_exports_and_duplicates():
    text = """
    # Full line comment
    export FOO=bar # inline comment
    BAR="hello # not comment"
    BAZ='single quoted \\n literal'
    ESCAPED="line1\\n\\"quoted\\""
    CONN=postgres://user:pass@host/db?ssl=true
    EMPTY_ONE=
    EMPTY_TWO=""
    DUP=first
    DUP=second
    INVALID LINE WITHOUT EQUALS
    9BAD_KEY=nope
    """
    parsed = parse_env_text(text)
    assert parsed.values["FOO"] == "bar"
    assert parsed.values["BAR"] == "hello # not comment"
    assert parsed.values["BAZ"] == "single quoted \\n literal"
    assert parsed.values["ESCAPED"] == 'line1\n"quoted"'
    assert parsed.values["CONN"] == "postgres://user:pass@host/db?ssl=true"
    assert parsed.values["EMPTY_ONE"] == ""
    assert parsed.values["EMPTY_TWO"] == ""
    assert parsed.values["DUP"] == "second"
    assert parsed.duplicates == ["DUP"]
    assert "9BAD_KEY" not in parsed.values


def test_compare_reports_all_categories():
    example = parse_env_text("A=1\nB=2\nC=3\n")
    env = parse_env_text("A=1\nB=\nEXTRA=9\nA=2\n")
    report = compare_envs(env, example)
    assert report.missing == ["C"]
    assert report.extra == ["EXTRA"]
    assert report.empty == ["B"]
    assert report.duplicates == ["A"]
    assert report.has_errors(strict=False) is True


def test_exit_codes_normal_strict_and_missing_example(tmp_path: Path):
    ex = tmp_path / ".env.example"
    env = tmp_path / ".env"
    ex.write_text("KEY_A=1\nKEY_B=2\n", encoding="utf-8")

    # Missing KEY_B -> exit 1
    env.write_text("KEY_A=ok\n", encoding="utf-8")
    assert main(["--env", str(env), "--example", str(ex)]) == 1

    # All required keys present, but extra & empty -> 0 normally, 1 with --strict
    env.write_text("KEY_A=ok\nKEY_B=\nEXTRA_KEY=val\n", encoding="utf-8")
    assert main(["--env", str(env), "--example", str(ex)]) == 0
    assert main(["--env", str(env), "--example", str(ex), "--strict"]) == 1

    # Missing example -> exit 2
    assert main(["--env", str(env), "--example", str(tmp_path / "nope.example")]) == 2


def test_fix_appends_missing_and_is_idempotent(tmp_path: Path):
    ex = tmp_path / ".env.example"
    env = tmp_path / ".env"
    ex.write_text("PORT=8080\nSECRET=\nHOST=\"localhost\"\n", encoding="utf-8")
    # No trailing newline on purpose
    env.write_text("PORT=3000", encoding="utf-8")

    added_first = fix_env_file(env, ex)
    assert added_first == ["SECRET", "HOST"]
    content = env.read_text(encoding="utf-8")
    assert content.startswith("PORT=3000\n")
    assert "SECRET=\n" in content
    assert 'HOST="localhost"\n' in content

    # Running fix again must do nothing and keep existing values intact
    added_second = fix_env_file(env, ex)
    assert added_second == []
    assert env.read_text(encoding="utf-8") == content


def test_json_output_and_no_secret_leakage(tmp_path: Path, capsys):
    ex = tmp_path / ".env.example"
    env = tmp_path / ".env"
    secret = "super_secret_token_do_not_leak"
    ex.write_text("API_KEY=\nEMPTY_KEY=\nMISSING_VAR=default_val\n", encoding="utf-8")
    env.write_text(f"API_KEY={secret}\nEXTRA_KEY={secret}\nEMPTY_KEY=\n", encoding="utf-8")

    code = main(["--env", str(env), "--example", str(ex), "--format", "json"])
    assert code == 1
    out = capsys.readouterr()
    assert secret not in out.out
    assert secret not in out.err
    data = json.loads(out.out)
    assert data["missing"] == ["MISSING_VAR"]
    assert data["extra"] == ["EXTRA_KEY"]
    assert data["empty"] == ["EMPTY_KEY"]
    assert data["ok"] is False


def test_no_color_env_disables_ansi(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    ex = tmp_path / ".env.example"
    env = tmp_path / ".env"
    ex.write_text("REQ=1\n", encoding="utf-8")
    env.write_text("", encoding="utf-8")

    code = main(["--env", str(env), "--example", str(ex)])
    assert code == 1
    stdout = capsys.readouterr().out
    assert "\033[" not in stdout
    assert "REQ" in stdout


def test_multiline_export_preserves_content_and_resumes_after_closing_quote():
    text = 'export NOTE="first  \r\n\r\n# still text\r\nINNER=value\r\n  \\"end\\"" # comment\r\nNEXT=yes'
    parsed = parse_env_text(text)
    assert parsed.values == {"NOTE": 'first  \n\n# still text\nINNER=value\n  "end"', "NEXT": "yes"}
    assert parsed.raw_values["NOTE"] == '"first  \n\n# still text\nINNER=value\n  \\"end\\""'


def test_multiline_fix_round_trips_and_does_not_add_embedded_keys(tmp_path):
    env = tmp_path / ".env"
    example = tmp_path / ".env.example"
    example.write_text('BLOCK="start\nVALUE=inside\nend"\n', encoding="utf-8")
    assert fix_env_file(env, example) == ["BLOCK"]
    assert env.read_text(encoding="utf-8") == example.read_text(encoding="utf-8")
    assert fix_env_file(env, example) == []


def test_unclosed_quote_does_not_hide_remaining_assignments():
    assert parse_env_text('A="unfinished\nB=ok').values["B"] == "ok"


def test_multiline_duplicate_uses_last_value_and_keeps_empty_lines():
    parsed = parse_env_text('A=old\nA="\nnew\n"\nB="separate"\n')
    assert parsed.duplicates == ["A"]
    assert parsed.values == {"A": "\nnew\n", "B": "separate"}


def test_multiline_annotation_only_after_closing_quote():
    parsed = parse_env_text('A="one\n# @int\ntwo" # @url\nB="one\n# @int\ntwo"')
    assert parsed.annotations == {"A": "url"}
    assert parsed.values["A"] == parsed.values["B"] == "one\n# @int\ntwo"


def test_annotations_follow_inline_comments_and_last_assignment():
    example = parse_env_text(
        'export PORT="" # @int seconds\nURL= # @url\nOTHER="x # @int"\n'
        'HASH=x#@url\nDUP= # @int\nDUP=last\nIGNORED= # @integer\n'
    )
    assert example.annotations == {"PORT": "int", "URL": "url"}
    env = parse_env_text('PORT="-10"\nURL=postgres://localhost:5432/db#part')
    assert compare_envs(env, example, check_types=True).invalid_types == {}


def test_check_types_is_opt_in_and_never_prints_values(tmp_path: Path, capsys):
    (tmp_path / ".env.example").write_text("PORT= # @int\nSITE= # @url\n", encoding="utf-8")
    (tmp_path / ".env").write_text("PORT=hidden\nSITE=https://example.org:private\n", encoding="utf-8")
    args = ["--env", str(tmp_path / ".env"), "--example", str(tmp_path / ".env.example")]
    assert main([*args, "--format", "json"]) == 0
    assert "invalid_types" not in json.loads(capsys.readouterr().out)

    assert main([*args, "--check-types"]) == 1
    text = capsys.readouterr().out
    assert "PORT (expected @int)" in text and "SITE (expected @url)" in text
    assert main([*args, "--check-types", "--format", "json"]) == 1
    output = capsys.readouterr().out
    data = json.loads(output)
    assert data["invalid_types"] == {"PORT": "int", "SITE": "url"}
    assert data["ok"] is False
    assert "hidden" not in text + output and "private" not in text + output


def test_missing_and_malformed_values_are_distinct():
    example = parse_env_text("A= # @int\nB= # @url\nC= # @int\nD= # @url")
    env = parse_env_text("A=\nB=relative/path\nD=http://[broken")
    report = compare_envs(env, example, check_types=True)
    assert report.missing == ["C"]
    assert report.invalid_types == {"A": "int", "B": "url", "D": "url"}
