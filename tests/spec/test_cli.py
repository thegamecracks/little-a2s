"""Conformance tests for the little-a2s command-line interface."""

from __future__ import annotations

import importlib
import json
import runpy
import socket
import struct
import sys
import time

import pytest

from little_a2s import A2S

from ._cli_helpers import (
    LoopbackServer,
    goldsource_info_payload,
    goldsource_multipart,
    invoke_cli,
    players_payload,
    rules_payload,
    run_cli_subprocess,
    simple_response,
    source_info_payload,
)

NULL_JSON = {"info": None, "players": None, "rules": None}


def _simple_info() -> bytes:
    return simple_response(source_info_payload())


def _simple_players(players: list[tuple[int, str, int, float]] | None = None) -> bytes:
    if players is None:
        players = [(1, "Alice", 7, 2.0)]
    return simple_response(players_payload(players))


def _simple_rules(rules: list[tuple[bytes, bytes]] | None = None) -> bytes:
    if rules is None:
        rules = [(b"rule", b"value")]
    return simple_response(rules_payload(rules))


def _all_good_responses() -> dict[str, bytes]:
    return {
        "info": _simple_info(),
        "players": _simple_players(),
        "rules": _simple_rules(),
    }


@pytest.mark.parametrize(
    "addr",
    [
        "",
        ":27015",
        "127.0.0.1:",
        "127.0.0.1",
        "127.0.0.1:notaport",
        "127.0.0.1:0",
        "127.0.0.1:65536",
        "127.0.0.1:-1",
    ],
)
def test_invalid_addresses_are_usage_errors(addr: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-001."""
    result = invoke_cli(
        capsys,
        "--no-info",
        "--no-players",
        "--no-rules",
        "-f",
        "json",
        addr,
    )

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr != ""


@pytest.mark.parametrize("port", ["1", "65535"])
def test_valid_port_boundaries_are_accepted(port: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-001."""
    result = invoke_cli(
        capsys,
        "--no-info",
        "--no-players",
        "--no-rules",
        "-f",
        "json",
        f"127.0.0.1:{port}",
    )

    assert result.returncode == 0
    assert json.loads(result.stdout) == NULL_JSON


def test_ipv6_literal_uses_last_colon(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-001."""
    with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
        sock.bind(("::1", 0))
        port = sock.getsockname()[1]

    result = invoke_cli(
        capsys,
        "--no-info",
        "--no-players",
        "--no-rules",
        "-f",
        "json",
        f"::1:{port}",
    )

    assert result.returncode == 0
    assert json.loads(result.stdout) == NULL_JSON


def test_all_sections_disabled_short_circuits_before_resolution(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-002."""
    result = invoke_cli(
        capsys,
        "--no-info",
        "--no-players",
        "--no-rules",
        "-f",
        "json",
        "256.256.256.256:27015",
    )

    assert result.returncode == 0
    assert json.loads(result.stdout) == NULL_JSON
    assert result.stderr == ""


@pytest.mark.parametrize(("fmt", "expected"), [("json", None), ("text", ""), ("none", "")])
def test_all_sections_disabled_prints_empty_or_null_by_format(
    fmt: str,
    expected: str | None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-002."""
    with LoopbackServer(_all_good_responses()) as server:
        result = invoke_cli(
            capsys,
            "--no-info",
            "--no-players",
            "--no-rules",
            "-f",
            fmt,
            server.addressee,
        )

        assert result.returncode == 0
        assert result.stderr == ""
        assert server.requests == []
        if fmt == "json":
            assert json.loads(result.stdout) == NULL_JSON
        else:
            assert result.stdout == expected


def test_sections_requested_in_order_by_default(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-002."""
    with LoopbackServer(_all_good_responses()) as server:
        result = invoke_cli(capsys, "-f", "json", server.addressee)

        assert result.returncode == 0
        assert server.sections == ["info", "players", "rules"]

    data = json.loads(result.stdout)
    assert data["info"] is not None
    assert data["players"] is not None
    assert data["rules"] is not None


@pytest.mark.parametrize(
    ("flag", "disabled", "expected_sections"),
    [
        ("--no-info", "info", ["players", "rules"]),
        ("--no-players", "players", ["info", "rules"]),
        ("--no-rules", "rules", ["info", "players"]),
    ],
)
def test_no_flag_disables_section(
    flag: str,
    disabled: str,
    expected_sections: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-002."""
    with LoopbackServer(_all_good_responses()) as server:
        result = invoke_cli(capsys, flag, "-f", "json", server.addressee)

        assert result.returncode == 0
        assert server.sections == expected_sections

    data = json.loads(result.stdout)
    assert data[disabled] is None
    for section in expected_sections:
        assert data[section] is not None


def test_goldsource_selects_goldsource_multipart_and_info_parsing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-003."""
    payload = goldsource_info_payload(name="Goldsource Multipart")
    with LoopbackServer({"info": goldsource_multipart(payload)}) as server:
        result = invoke_cli(
            capsys,
            "--goldsource",
            "--no-players",
            "--no-rules",
            "-f",
            "json",
            server.addressee,
        )

        assert result.returncode == 0
        assert server.sections == ["info"]

    data = json.loads(result.stdout)
    assert data["info"] is not None
    assert data["info"]["name"] == "Goldsource Multipart"
    assert data["info"]["address"] == "127.0.0.1:27015"


def test_goldsource_flag_logs_deprecation_warning(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-003."""
    payload = goldsource_info_payload(name="Deprecated")
    with LoopbackServer({"info": simple_response(payload)}) as server:
        result = invoke_cli(
            capsys,
            "--goldsource",
            "--no-players",
            "--no-rules",
            "-f",
            "json",
            server.addressee,
        )

    assert result.returncode == 0
    assert "deprecated" in result.stderr.lower()
    assert json.loads(result.stdout)["info"]["name"] == "Deprecated"


def test_goldsource_json_info_includes_nested_mod(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-003, CLI-009."""
    mod = ("http://mod.test/", "http://dl.test/", 7, 12345, 1, 0)
    payload = goldsource_info_payload(
        address="127.0.0.1:27016",
        name="Modded Server",
        map_name="cs_assault",
        folder="cstrike",
        game="Counter-Strike",
        players=2,
        max_players=32,
        protocol=47,
        server_type=b"d",
        environment=b"l",
        visibility=0,
        mod=mod,
        vac=0,
        bots=0,
    )
    with LoopbackServer({"info": simple_response(payload)}) as server:
        result = invoke_cli(
            capsys,
            "--goldsource",
            "--no-players",
            "--no-rules",
            "-f",
            "json",
            server.addressee,
        )

    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["info"] == {
        "address": "127.0.0.1:27016",
        "name": "Modded Server",
        "map": "cs_assault",
        "folder": "cstrike",
        "game": "Counter-Strike",
        "players": 2,
        "max_players": 32,
        "protocol": 47,
        "type": 100,
        "environment": 108,
        "visibility": 0,
        "mod": {
            "link": "http://mod.test/",
            "download_link": "http://dl.test/",
            "version": 7,
            "size": 12345,
            "type": 1,
            "dll": 0,
        },
        "vac": 0,
        "bots": 0,
    }


def test_strict_aborts_on_first_failure_with_empty_stdout(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-003, CLI-006."""
    responses = {
        "info": _simple_info(),
        "players": simple_response(b"\x7f"),
        "rules": _simple_rules(),
    }
    with LoopbackServer(responses) as server:
        result = invoke_cli(capsys, "--strict", "--timeout", "0.5", "-f", "json", server.addressee)

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr != ""
        assert server.sections == ["info", "players"]


@pytest.mark.parametrize("timeout", ["0", "-1", "-0.5", "nan", "inf", "-inf"])
def test_invalid_timeout_values_are_usage_errors(
    timeout: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-003."""
    result = invoke_cli(
        capsys,
        "--no-info",
        "--no-players",
        "--no-rules",
        "--timeout",
        timeout,
        "127.0.0.1:27015",
    )

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr != ""


def test_default_timeout_is_one_second(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-003."""
    with LoopbackServer() as server:
        start = time.monotonic()
        result = invoke_cli(
            capsys,
            "--no-players",
            "--no-rules",
            "-f",
            "json",
            server.addressee,
        )
        elapsed = time.monotonic() - start

    assert result.returncode == 0
    assert json.loads(result.stdout)["info"] is None
    assert elapsed >= 0.8


@pytest.mark.parametrize("flag", ["-v", "--verbose"])
def test_verbose_increases_logging(
    flag: str,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Requirement: CLI-003."""
    with LoopbackServer(_all_good_responses()) as server:
        caplog.clear()
        baseline = invoke_cli(
            capsys,
            "--no-players",
            "--no-rules",
            "-f",
            "json",
            server.addressee,
        )
        baseline_records = len(caplog.records)
        caplog.clear()
        verbose = invoke_cli(
            capsys,
            flag,
            "--no-players",
            "--no-rules",
            "-f",
            "json",
            server.addressee,
        )
        verbose_records = len(caplog.records)

    assert baseline.returncode == 0
    assert verbose.returncode == 0
    assert verbose.stderr != ""
    assert verbose_records > baseline_records


def test_output_format_selection_and_streams(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-004, CLI-007."""
    with LoopbackServer(_all_good_responses()) as server:
        default = invoke_cli(capsys, server.addressee)
        text = invoke_cli(capsys, "-f", "text", server.addressee)
        json_result = invoke_cli(capsys, "--format", "json", server.addressee)
        none_result = invoke_cli(capsys, "-f", "none", server.addressee)

    assert default.returncode == 0
    assert text.returncode == 0
    assert json_result.returncode == 0
    assert none_result.returncode == 0

    assert "A2S_INFO:" in default.stdout
    assert "A2S_INFO:" in text.stdout
    assert set(json.loads(json_result.stdout)) == {"info", "players", "rules"}
    assert none_result.stdout == ""


def test_format_none_stdout_empty_even_on_failure(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-004, CLI-007."""
    malformed = simple_response(b"\x7f")
    with LoopbackServer({"info": malformed, "players": malformed, "rules": malformed}) as server:
        result = invoke_cli(capsys, "-f", "none", "--timeout", "0.5", server.addressee)

    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr != ""


def test_resolution_prefers_ipv4(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-005."""
    host = "cli-conformance.invalid"
    calls: list[tuple[str, int, float, bool, bool]] = []
    with LoopbackServer({"info": _simple_info()}) as server:

        def client_factory(
            requested_host: str,
            port: int,
            *,
            timeout: float,
            prefer_ipv4: bool,
            goldsource: bool,
        ) -> A2S:
            calls.append((requested_host, port, timeout, prefer_ipv4, goldsource))
            return A2S.from_addr(
                "127.0.0.1",
                server.port,
                timeout=timeout,
                prefer_ipv4=prefer_ipv4,
            )

        result = invoke_cli(
            capsys,
            "--no-players",
            "--no-rules",
            "--timeout",
            "0.3",
            "-f",
            "json",
            f"{host}:{server.port}",
            client_factory=client_factory,
        )

        assert result.returncode == 0
        assert server.sections == ["info"]

    assert calls == [(host, server.port, 0.3, True, False)]
    data = json.loads(result.stdout)
    assert data["info"] is not None


def test_requested_timeout_applies_to_query(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-003, CLI-005, CLI-006."""
    with LoopbackServer() as server:
        start = time.monotonic()
        result = invoke_cli(
            capsys,
            "--no-players",
            "--no-rules",
            "--timeout",
            "0.2",
            "-f",
            "json",
            server.addressee,
        )
        elapsed = time.monotonic() - start

        assert result.returncode == 0
        assert server.sections == ["info"]

    assert json.loads(result.stdout)["info"] is None
    assert elapsed >= 0.1
    assert elapsed < 3.0
    assert result.stderr != ""


def test_nonstrict_failure_logs_and_continues(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-006."""
    responses = {
        "info": _simple_info(),
        "players": simple_response(b"\x7f"),
        "rules": _simple_rules(),
    }
    with LoopbackServer(responses) as server:
        result = invoke_cli(capsys, "--timeout", "0.5", "-f", "json", server.addressee)

        assert result.returncode == 0
        assert server.sections == ["info", "players", "rules"]

    data = json.loads(result.stdout)
    assert data["info"] is not None
    assert data["players"] is None
    assert data["rules"] is not None
    assert result.stderr != ""


def test_nonstrict_all_failures_exit_zero(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-006."""
    malformed = simple_response(b"\x7f")
    with LoopbackServer({"info": malformed, "players": malformed, "rules": malformed}) as server:
        result = invoke_cli(capsys, "--timeout", "0.5", "-f", "json", server.addressee)

        assert result.returncode == 0
        assert server.sections == ["info", "players", "rules"]

    assert json.loads(result.stdout) == NULL_JSON
    assert result.stderr != ""


@pytest.mark.parametrize(
    ("extra_args", "expected_returncode"),
    [([], 0), (["--strict"], 1)],
)
def test_resolution_failure_exit_behavior(
    extra_args: list[str],
    expected_returncode: int,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-006."""
    args = ["--timeout", "0.5", "-f", "json", *extra_args, "256.256.256.256:27015"]

    result = invoke_cli(capsys, *args)

    assert result.returncode == expected_returncode
    assert result.stderr != ""
    if extra_args:
        assert result.stdout == ""
    else:
        assert json.loads(result.stdout) == NULL_JSON


def test_json_top_level_keys_and_null_sections(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-008."""
    responses = {
        "info": simple_response(b"\x7f"),
        "players": _simple_players(),
        "rules": _simple_rules(),
    }
    with LoopbackServer(responses) as server:
        result = invoke_cli(
            capsys,
            "--no-rules",
            "--timeout",
            "0.5",
            "-f",
            "json",
            server.addressee,
        )

    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert set(data) == {"info", "players", "rules"}
    assert data["info"] is None
    assert data["players"] == [{"index": 1, "name": "Alice", "score": 7, "duration": 2.0}]
    assert data["rules"] is None


def test_json_info_mirrors_source_fields_with_enums_and_nullable_extra(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-008, CLI-009."""
    extra_data = struct.pack("<H", 27015) + b"tag1,tag2\x00"
    payload = source_info_payload(
        protocol=17,
        name="JSON Server",
        map_name="de_json",
        folder="folder",
        game="Game Name",
        app_id=730,
        players=7,
        max_players=32,
        bots=2,
        server_type=b"l",
        environment=b"w",
        visibility=1,
        vac=0,
        version="9.8.7",
        extra_flag=0x80 | 0x20,
        extra_data=extra_data,
    )
    with LoopbackServer({"info": simple_response(payload)}) as server:
        result = invoke_cli(capsys, "--no-players", "--no-rules", "-f", "json", server.addressee)

    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert set(data) == {"info", "players", "rules"}
    assert data["players"] is None
    assert data["rules"] is None
    assert data["info"] == {
        "protocol": 17,
        "name": "JSON Server",
        "map": "de_json",
        "folder": "folder",
        "game": "Game Name",
        "id": 730,
        "players": 7,
        "max_players": 32,
        "bots": 2,
        "type": 108,
        "environment": 119,
        "visibility": 1,
        "vac": 0,
        "version": "9.8.7",
        "extra": {
            "port": 27015,
            "steam_id": None,
            "spectator_port": None,
            "spectator_name": None,
            "keywords": "tag1,tag2",
            "game_id": None,
        },
    }


def test_json_players_lists_fields(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-010."""
    players = [
        (1, "Alice", -5, 12.5),
        (2, "Bob", 7, 0.0),
    ]
    with LoopbackServer({"players": _simple_players(players)}) as server:
        result = invoke_cli(capsys, "--no-info", "--no-rules", "-f", "json", server.addressee)

    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["info"] is None
    assert data["rules"] is None
    assert data["players"] == [
        {"index": 1, "name": "Alice", "score": -5, "duration": 12.5},
        {"index": 2, "name": "Bob", "score": 7, "duration": 0.0},
    ]


def test_json_empty_players_is_empty_list(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-010."""
    with LoopbackServer({"players": _simple_players([])}) as server:
        result = invoke_cli(capsys, "--no-info", "--no-rules", "-f", "json", server.addressee)

    assert result.returncode == 0
    assert json.loads(result.stdout)["players"] == []


def test_json_rules_utf8_strings(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-011."""
    rules = [
        (b"alpha", b"beta"),
        ("ключ".encode(), "значение".encode()),
        (b"multi", b"a\nb"),
    ]
    with LoopbackServer({"rules": _simple_rules(rules)}) as server:
        result = invoke_cli(capsys, "--no-info", "--no-players", "-f", "json", server.addressee)

    assert result.returncode == 0
    assert json.loads(result.stdout)["rules"] == {
        "alpha": "beta",
        "ключ": "значение",
        "multi": "a\nb",
    }


def test_json_rules_invalid_utf8_escapes_all_names_and_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-011."""
    rules = [
        (b"plain", b"ascii"),
        (b"caf\xc3\xa9", b"na\xc3\xafve"),
        (b"bad\xe8", b"x"),
        (b"line\nbreak", b"tab\tvalue"),
    ]
    with LoopbackServer({"rules": _simple_rules(rules)}) as server:
        result = invoke_cli(capsys, "--no-info", "--no-players", "-f", "json", server.addressee)

    assert result.returncode == 0
    assert json.loads(result.stdout)["rules"] == {
        "plain": "ascii",
        "caf\\xc3\\xa9": "na\\xc3\\xafve",
        "bad\\xe8": "x",
        "line\\x0abreak": "tab\\x09value",
    }


def test_text_headings_for_selected_sections(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-012."""
    with LoopbackServer(_all_good_responses()) as server:
        full = invoke_cli(capsys, "-f", "text", server.addressee)
        without_rules = invoke_cli(capsys, "--no-rules", "-f", "text", server.addressee)

    assert full.returncode == 0
    assert without_rules.returncode == 0
    assert "A2S_INFO:" in full.stdout
    assert "A2S_PLAYER:" in full.stdout
    assert "A2S_RULES:" in full.stdout
    assert "A2S_INFO:" in without_rules.stdout
    assert "A2S_PLAYER:" in without_rules.stdout
    assert "A2S_RULES:" not in without_rules.stdout


def test_text_omits_failed_section(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-006, CLI-012."""
    responses = {
        "info": simple_response(b"\x7f"),
        "players": _simple_players(),
        "rules": _simple_rules(),
    }
    with LoopbackServer(responses) as server:
        result = invoke_cli(capsys, "-f", "text", "--timeout", "0.5", server.addressee)

    assert result.returncode == 0
    assert "A2S_INFO:" not in result.stdout
    assert "A2S_PLAYER:" in result.stdout
    assert "A2S_RULES:" in result.stdout
    assert result.stderr != ""


def test_text_escapes_newlines_and_controls(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-012."""
    responses = {
        "info": simple_response(source_info_payload(name="Info\nName")),
        "players": simple_response(
            players_payload([(1, "Player\nOne\x01", 77, 2.0)]),
        ),
        "rules": simple_response(
            rules_payload([(b"rule\nkey", b"value\nend")]),
        ),
    }
    with LoopbackServer(responses) as server:
        result = invoke_cli(capsys, "-f", "text", server.addressee)

    assert result.returncode == 0
    assert "A2S_INFO:" in result.stdout
    assert "A2S_PLAYER:" in result.stdout
    assert "A2S_RULES:" in result.stdout
    assert "Info\\nName" in result.stdout
    assert "Player\\nOne" in result.stdout
    assert "rule\\nkey" in result.stdout
    assert "value\\nend" in result.stdout
    assert "Info\nName" not in result.stdout
    assert "\x01" not in result.stdout

    player_lines = [line for line in result.stdout.splitlines() if "Player\\nOne" in line]
    assert len(player_lines) == 1
    assert "77" in player_lines[0]

    rule_lines = [line for line in result.stdout.splitlines() if "rule\\nkey" in line]
    assert len(rule_lines) == 1
    assert "value\\nend" in rule_lines[0]


def test_text_rules_valid_utf8_not_escaped(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: CLI-012."""
    rules = [(b"caf\xc3\xa9", b"na\xc3\xafve")]
    with LoopbackServer({"rules": _simple_rules(rules)}) as server:
        result = invoke_cli(capsys, "--no-info", "--no-players", "-f", "text", server.addressee)

    assert result.returncode == 0
    assert "café" in result.stdout
    assert "naïve" in result.stdout
    assert "\\xc3" not in result.stdout


def test_text_rules_invalid_utf8_escapes_all_names_and_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Requirement: CLI-012."""
    rules = [
        (b"plain", b"ascii"),
        (b"caf\xc3\xa9", b"na\xc3\xafve"),
        (b"bad\xe8", b"x"),
    ]
    with LoopbackServer({"rules": _simple_rules(rules)}) as server:
        result = invoke_cli(capsys, "--no-info", "--no-players", "-f", "text", server.addressee)

    assert result.returncode == 0
    assert "plain" in result.stdout
    assert "ascii" in result.stdout
    assert "caf\\xc3\\xa9" in result.stdout
    assert "na\\xc3\\xafve" in result.stdout
    assert "bad\\xe8" in result.stdout
    assert "café" not in result.stdout
    assert "naïve" not in result.stdout

    rule_lines = [line for line in result.stdout.splitlines() if "caf\\xc3\\xa9" in line]
    assert len(rule_lines) == 1
    assert "na\\xc3\\xafve" in rule_lines[0]


def test_module_entrypoint_wiring_in_process(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The module entrypoint imports and invokes main() when run as __main__.

    Requirement: CLI-001, CLI-002
    """
    module = importlib.import_module("little_a2s.__main__")
    assert callable(module.main)
    monkeypatch.delitem(sys.modules, "little_a2s.__main__")

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "little_a2s",
            "--no-info",
            "--no-players",
            "--no-rules",
            "-f",
            "json",
            "127.0.0.1:27015",
        ],
    )
    with pytest.raises(SystemExit) as exc_info:
        runpy.run_module("little_a2s.__main__", run_name="__main__")
    assert exc_info.value.code == 0
    assert json.loads(capsys.readouterr().out) == NULL_JSON


def test_module_entrypoint_no_request_short_circuit() -> None:
    """Requirement: CLI-002."""
    result = run_cli_subprocess(
        "--no-info",
        "--no-players",
        "--no-rules",
        "-f",
        "json",
        "256.256.256.256:27015",
    )

    assert result.returncode == 0
    assert json.loads(result.stdout) == NULL_JSON
    assert result.stderr == ""


def test_module_entrypoint_usage_error() -> None:
    """Requirement: CLI-001."""
    result = run_cli_subprocess(
        "--no-info",
        "--no-players",
        "--no-rules",
        "-f",
        "json",
        "127.0.0.1",
    )

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr != ""


def test_module_entrypoint_strict_failure_exit_code() -> None:
    """Requirement: CLI-003, CLI-006."""
    with LoopbackServer({"info": simple_response(b"\x7f")}) as server:
        result = run_cli_subprocess(
            "--strict",
            "--no-players",
            "--no-rules",
            "--timeout",
            "0.5",
            "-f",
            "json",
            server.addressee,
        )

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr != ""
