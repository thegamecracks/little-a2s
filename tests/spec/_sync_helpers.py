"""Loopback UDP helpers and wire payload builders for sync client tests."""

from __future__ import annotations

import socket
import struct
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from types import TracebackType
from typing import Self


def cstring(value: str | bytes) -> bytes:
    """Encode a cstring field from text or raw bytes."""
    if isinstance(value, str):
        value = value.encode("utf-8")
    return value + b"\x00"


def simple_datagram(payload: bytes) -> bytes:
    """Frame a simple response payload."""
    return struct.pack("<i", -1) + payload


def challenge_datagram(challenge: int) -> bytes:
    """Build a simple challenge response datagram."""
    return simple_datagram(b"\x41" + struct.pack("<i", challenge))


def malformed_challenge_datagram(challenge: int) -> bytes:
    """Build a challenge payload with unexpected trailing data."""
    return simple_datagram(b"\x41" + struct.pack("<i", challenge) + b"\x00")


def source_info_payload(*, name: str = "Source Server") -> bytes:
    """Build a Source INFO payload including its format selector."""
    return (
        b"\x49"
        + bytes([17])
        + cstring(name)
        + cstring("de_dust2")
        + cstring("csgo")
        + cstring("Counter-Strike")
        + struct.pack("<H", 730)
        + bytes([2, 16, 0])
        + b"d"
        + b"l"
        + b"\x00"
        + b"\x00"
        + cstring("1.0.0.0")
    )


def goldsource_info_payload(*, name: str = "Goldsource Server") -> bytes:
    """Build a Goldsource INFO payload including its format selector."""
    return (
        b"\x6d"
        + cstring("127.0.0.1:27015")
        + cstring(name)
        + cstring("crossfire")
        + cstring("valve")
        + cstring("Half-Life")
        + bytes([1, 12, 48])
        + b"d"
        + b"l"
        + b"\x00"
        + b"\x00"
        + b"\x00"
        + b"\x00"
        + b"\x00"
    )


def players_payload(*, name: str = "Alice", index: int = 0, score: int = 10) -> bytes:
    """Build a one-player PLAYER payload."""
    return (
        b"\x44"
        b"\x01" + bytes([index]) + cstring(name) + struct.pack("<i", score) + struct.pack("<f", 1.5)
    )


def rules_payload(rules: tuple[tuple[bytes, bytes], ...] = ((b"friendlyfire", b"1"),)) -> bytes:
    """Build a RULES payload from raw byte entries."""
    payload = b"\x45" + struct.pack("<H", len(rules))
    for name, value in rules:
        payload += cstring(name) + cstring(value)
    return payload


def source_multipart(
    *,
    response_id: int,
    total: int,
    current: int,
    payload: bytes,
    size: int = 1248,
) -> bytes:
    """Frame one uncompressed Source multipart datagram."""
    return (
        struct.pack("<i", -2)
        + struct.pack("<I", response_id)
        + bytes([total, current])
        + struct.pack("<H", size)
        + payload
    )


def goldsource_multipart(
    *,
    response_id: int,
    total: int,
    current: int,
    payload: bytes,
) -> bytes:
    """Frame one Goldsource multipart datagram."""
    packed = (current << 4) | total
    return struct.pack("<i", -2) + struct.pack("<I", response_id) + bytes([packed]) + payload


def packet_challenge(datagram: bytes) -> int:
    """Read the signed challenge at the end of a client request packet."""
    return struct.unpack("<i", datagram[-4:])[0]


def make_client_socket(
    *,
    family: int = socket.AF_INET,
    timeout: float | None = 0.5,
) -> socket.socket:
    """Create a loopback UDP socket suitable for passing to A2S."""
    sock = socket.socket(family, socket.SOCK_DGRAM)
    bind_address = ("::1", 0) if family == socket.AF_INET6 else ("127.0.0.1", 0)
    sock.bind(bind_address)
    sock.settimeout(timeout)
    return sock


Handler = Callable[["UDPServer", bytes, tuple], None]


class UDPServer:
    """A loopback UDP server driven by a request handler in a thread."""

    def __init__(self, handler: Handler | None = None, *, family: int = socket.AF_INET) -> None:
        self.family = family
        self.sock = socket.socket(family, socket.SOCK_DGRAM)
        bind_address = ("::1", 0) if family == socket.AF_INET6 else ("127.0.0.1", 0)
        self.sock.bind(bind_address)
        self.sock.settimeout(0.05)
        self.raw_address = self.sock.getsockname()
        self.address = (self.raw_address[0], self.raw_address[1])
        self.requests: list[bytes] = []
        self.peers: list[tuple] = []
        self.errors: list[BaseException] = []
        self._handler = handler
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._stop.set()
        # Wake the blocked recvfrom so join does not wait for the socket timeout.
        with suppress(OSError):
            self.sock.sendto(b"", self.raw_address)
        self._thread.join(timeout=1.0)
        self.sock.close()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                data, peer = self.sock.recvfrom(65535)
            except TimeoutError:
                continue
            except OSError:
                break

            # Ignore the wake-up datagram (or anything racing with shutdown).
            if self._stop.is_set():
                break
            self.requests.append(data)
            self.peers.append(peer)
            if self._handler is not None:
                try:
                    self._handler(self, data, peer)
                except BaseException as exc:  # noqa: BLE001
                    self.errors.append(exc)

    def send(self, data: bytes, peer: tuple) -> None:
        """Send a datagram to a client peer address."""
        self.sock.sendto(data, peer)

    def wait_for_requests(self, count: int, timeout: float = 0.5) -> bool:
        """Wait until at least count requests have been received."""
        deadline = time.monotonic() + timeout
        while len(self.requests) < count and time.monotonic() < deadline:
            time.sleep(0.005)
        return len(self.requests) >= count
