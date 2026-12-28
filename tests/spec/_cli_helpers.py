"""Helpers for exercising the little-a2s CLI against loopback UDP servers."""

from __future__ import annotations

import os
import socket
import struct
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, Self

REPO_ROOT = Path(__file__).resolve().parents[2]

SIMPLE_HEADER = b"\xff\xff\xff\xff"
MULTI_HEADER = b"\xfe\xff\xff\xff"


def cstring(value: str | bytes) -> bytes:
    """Encode a cstring, accepting text or raw bytes."""
    data = value.encode("utf-8") if isinstance(value, str) else value
    return data + b"\x00"


def simple_response(payload: bytes) -> bytes:
    """Frame a response payload in a simple datagram."""
    return SIMPLE_HEADER + payload


def source_info_payload(  # noqa: PLR0913
    *,
    protocol: int = 17,
    name: str = "Test Server",
    map_name: str = "de_dust2",
    folder: str = "cstrike",
    game: str = "Counter-Strike",
    app_id: int = 240,
    players: int = 3,
    max_players: int = 16,
    bots: int = 1,
    server_type: bytes = b"d",
    environment: bytes = b"l",
    visibility: int = 0,
    vac: int = 1,
    version: str = "1.0.0.1",
    extra_flag: int | None = None,
    extra_data: bytes = b"",
) -> bytes:
    """Build a Source INFO payload."""
    data = bytearray(b"\x49")
    data.append(protocol)
    data.extend(cstring(name))
    data.extend(cstring(map_name))
    data.extend(cstring(folder))
    data.extend(cstring(game))
    data.extend(struct.pack("<H", app_id))
    data.extend(bytes([players, max_players, bots]))
    data.extend(server_type)
    data.extend(environment)
    data.extend(bytes([visibility, vac]))
    data.extend(cstring(version))
    if extra_flag is not None:
        data.append(extra_flag)
        data.extend(extra_data)
    return bytes(data)


def goldsource_info_payload(  # noqa: PLR0913
    *,
    address: str = "127.0.0.1:27015",
    name: str = "Old School Server",
    map_name: str = "cs_assault",
    folder: str = "cstrike",
    game: str = "Counter-Strike",
    players: int = 2,
    max_players: int = 32,
    protocol: int = 47,
    server_type: bytes = b"d",
    environment: bytes = b"l",
    visibility: int = 0,
    mod: tuple[str, str, int, int, int, int] | None = None,
    vac: int = 0,
    bots: int = 0,
) -> bytes:
    """Build a Goldsource INFO payload."""
    data = bytearray(b"\x6d")
    data.extend(cstring(address))
    data.extend(cstring(name))
    data.extend(cstring(map_name))
    data.extend(cstring(folder))
    data.extend(cstring(game))
    data.extend(bytes([players, max_players, protocol]))
    data.extend(server_type)
    data.extend(environment)
    data.append(visibility)
    if mod is None:
        data.append(0)
    else:
        link, download_link, version, size, mod_type, dll = mod
        data.append(1)
        data.extend(cstring(link))
        data.extend(cstring(download_link))
        data.append(0)
        data.extend(struct.pack("<I", version))
        data.extend(struct.pack("<I", size))
        data.extend(bytes([mod_type, dll]))
    data.extend(bytes([vac, bots]))
    return bytes(data)


def players_payload(players: list[tuple[int, str, int, float]]) -> bytes:
    """Build a players payload from (index, name, score, duration) records."""
    data = bytearray(b"\x44")
    data.append(len(players))
    for index, name, score, duration in players:
        data.append(index)
        data.extend(cstring(name))
        data.extend(struct.pack("<i", score))
        data.extend(struct.pack("<f", duration))
    return bytes(data)


def rules_payload(rules: list[tuple[bytes, bytes]]) -> bytes:
    """Build a rules payload from raw name/value pairs."""
    data = bytearray(b"\x45")
    data.extend(struct.pack("<H", len(rules)))
    for name, value in rules:
        data.extend(cstring(name))
        data.extend(cstring(value))
    return bytes(data)


def source_multipart(payload: bytes, *, response_id: int = 42, total: int = 2) -> list[bytes]:
    """Split a payload into standard Source multipart datagrams."""
    chunk_size = max(1, (len(payload) + total - 1) // total)
    parts = [payload[i : i + chunk_size] for i in range(0, len(payload), chunk_size)]
    if len(parts) != total:
        total = len(parts)
    datagrams = []
    for current, part in enumerate(parts):
        header = (
            MULTI_HEADER
            + struct.pack("<I", response_id)
            + bytes([total, current])
            + struct.pack("<H", 4096)
        )
        datagrams.append(header + part)
    return datagrams


def goldsource_multipart(
    payload: bytes,
    *,
    response_id: int = 42,
    total: int = 2,
) -> list[bytes]:
    """Split a payload into Goldsource multipart datagrams."""
    chunk_size = max(1, (len(payload) + total - 1) // total)
    parts = [payload[i : i + chunk_size] for i in range(0, len(payload), chunk_size)]
    total = len(parts)
    datagrams = []
    for current, part in enumerate(parts):
        header = MULTI_HEADER + struct.pack("<I", response_id) + bytes([(current << 4) | total])
        datagrams.append(header + part)
    return datagrams


@dataclass(frozen=True)
class ReceivedRequest:
    """One request datagram observed by the loopback server."""

    section: str
    datagram: bytes


ResponseSpec = bytes | list[bytes] | Callable[[ReceivedRequest], list[bytes]]


class LoopbackServer:
    """A minimal UDP server answering A2S requests on an ephemeral port."""

    def __init__(self, responses: Mapping[str, ResponseSpec] | None = None) -> None:
        """Create a server with responses keyed by section name."""
        self.responses = dict(responses or {})
        self.port = 0
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._requests: list[ReceivedRequest] = []
        self._lock = threading.Lock()

    @property
    def addressee(self) -> str:
        """Return the loopback host:port address string."""
        return f"127.0.0.1:{self.port}"

    @property
    def requests(self) -> list[ReceivedRequest]:
        """Return a snapshot of the requests received so far."""
        with self._lock:
            return list(self._requests)

    @property
    def sections(self) -> list[str]:
        """Return the requested section names in arrival order."""
        return [request.section for request in self.requests]

    def __enter__(self) -> Self:
        """Bind the loopback socket and start serving requests."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(0.05)
        self._sock = sock
        self.port = sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Stop the serving thread and close the socket."""
        self._stop.set()
        # Wake the blocked recvfrom so join does not wait for the socket timeout.
        if self._sock is not None:
            with suppress(OSError):
                self._sock.sendto(b"", ("127.0.0.1", self.port))
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self._sock is not None:
            self._sock.close()

    def _serve(self) -> None:
        assert self._sock is not None
        sock = self._sock
        while not self._stop.is_set():
            try:
                data, addr = sock.recvfrom(65535)
            except TimeoutError:
                continue
            except OSError:
                break
            # Ignore the wake-up datagram (or anything racing with shutdown).
            if self._stop.is_set():
                break
            request = ReceivedRequest(section=_classify_request(data), datagram=data)
            with self._lock:
                self._requests.append(request)
            spec = self.responses.get(request.section)
            if spec is None:
                continue
            if isinstance(spec, bytes):
                datagrams = [spec]
            elif isinstance(spec, list):
                datagrams = list(spec)
            else:
                datagrams = spec(request)
            for datagram in datagrams:
                sock.sendto(datagram, addr)


def _classify_request(datagram: bytes) -> str:
    if len(datagram) < 5:
        return "unknown"
    selector = datagram[4]
    if selector == 0x54:
        return "info"
    if selector == 0x55:
        return "players"
    if selector == 0x56:
        return "rules"
    return "unknown"


def run_cli(
    *args: str,
    timeout: float = 10.0,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run ``python -m little_a2s`` with the given arguments."""
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "little_a2s", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        env=dict(env) if env is not None else None,
        cwd=REPO_ROOT,
        check=False,
    )


def write_resolver_sitecustomize(
    directory: Path,
    *,
    host: str,
    results: list[tuple[int, int, int, str, tuple[Any, ...]]],
    log_path: Path,
) -> dict[str, str]:
    """Create a sitecustomize.py overriding getaddrinfo for one host."""
    script = (
        "import socket\n"
        "_original_getaddrinfo = socket.getaddrinfo\n"
        f"_TARGET_HOST = {host!r}\n"
        f"_LOG_PATH = {str(log_path)!r}\n"
        f"_RESULTS = {results!r}\n"
        "def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):\n"
        "    with open(_LOG_PATH, 'a', encoding='utf-8') as handle:\n"
        "        handle.write(f'{host}:{port}\\n')\n"
        "    if host == _TARGET_HOST:\n"
        "        return list(_RESULTS)\n"
        "    return _original_getaddrinfo(host, port, family, type, proto, flags)\n"
        "socket.getaddrinfo = getaddrinfo\n"
    )
    (directory / "sitecustomize.py").write_text(script, encoding="utf-8")
    env = dict(os.environ)
    previous = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(directory) if not previous else str(directory) + os.pathsep + previous
    return env
