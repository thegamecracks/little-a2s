"""Self-contained helpers for async client conformance tests."""

from __future__ import annotations

import asyncio
import socket
import struct
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from typing import TypeGuard, cast

Address = tuple[str, int] | tuple[str, int, int, int]


def simple(datagram_payload: bytes) -> bytes:
    """Wrap a payload in a simple-response framing header."""
    return b"\xff\xff\xff\xff" + datagram_payload


def challenge_payload(value: int) -> bytes:
    """Build an S2C_CHALLENGE payload."""
    return b"\x41" + struct.pack("<i", value)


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
    server_type: int = ord("d"),
    environment: int = ord("l"),
    visibility: int = 0,
    vac: int = 1,
    version: str = "1.0.0.0",
    extra: bytes = b"",
) -> bytes:
    """Build a valid Source A2S_INFO payload."""
    return b"".join(
        (
            b"\x49",
            bytes((protocol,)),
            name.encode() + b"\x00",
            map_name.encode() + b"\x00",
            folder.encode() + b"\x00",
            game.encode() + b"\x00",
            struct.pack("<H", app_id),
            bytes((players, max_players, bots, server_type, environment, visibility, vac)),
            version.encode() + b"\x00",
            extra,
        ),
    )


def goldsource_info_payload(  # noqa: PLR0913
    *,
    address: str = "127.0.0.1:27015",
    name: str = "Goldsource Server",
    map_name: str = "cs_assault",
    folder: str = "cstrike",
    game: str = "Counter-Strike",
    players: int = 2,
    max_players: int = 16,
    protocol: int = 47,
    server_type: int = ord("d"),
    environment: int = ord("l"),
    visibility: int = 0,
    mod: bytes = b"\x00",
    vac: int = 1,
    bots: int = 0,
) -> bytes:
    """Build a valid Goldsource A2S_INFO payload."""
    return b"".join(
        (
            b"\x6d",
            address.encode() + b"\x00",
            name.encode() + b"\x00",
            map_name.encode() + b"\x00",
            folder.encode() + b"\x00",
            game.encode() + b"\x00",
            bytes((players, max_players, protocol, server_type, environment, visibility)),
            mod,
            bytes((vac, bots)),
        ),
    )


def players_payload(players: list[tuple[int, str, int, float]] | None = None) -> bytes:
    """Build a valid A2S_PLAYER payload."""
    entries = players or []
    parts = [b"\x44", bytes((len(entries),))]
    for index, name, score, duration in entries:
        parts.extend(
            (
                bytes((index,)),
                name.encode() + b"\x00",
                struct.pack("<i", score),
                struct.pack("<f", duration),
            ),
        )
    return b"".join(parts)


def rules_payload(rules: list[tuple[bytes, bytes]] | None = None) -> bytes:
    """Build a valid A2S_RULES payload."""
    entries = rules or []
    parts = [b"\x45", struct.pack("<H", len(entries))]
    for name, value in entries:
        parts.extend((name + b"\x00", value + b"\x00"))
    return b"".join(parts)


def source_multipart(parts: list[bytes], *, response_id: int = 1, size: int = 1248) -> list[bytes]:
    """Build Source multipart response datagrams for the given payload parts."""
    total = len(parts)
    datagrams = []
    for current, part in enumerate(parts):
        header = b"\xfe\xff\xff\xff" + struct.pack("<IBBH", response_id, total, current, size)
        datagrams.append(header + part)
    return datagrams


def goldsource_multipart(parts: list[bytes], *, response_id: int = 1) -> list[bytes]:
    """Build Goldsource multipart response datagrams for the given payload parts."""
    total = len(parts)
    datagrams = []
    for current, part in enumerate(parts):
        number = (current << 4) | total
        header = b"\xfe\xff\xff\xff" + struct.pack("<IB", response_id, number)
        datagrams.append(header + part)
    return datagrams


def request_challenge(packet: bytes) -> int:
    """Extract the signed challenge trailer from a serialized client packet."""
    return int.from_bytes(packet[-4:], "little", signed=True)


def request_selector(packet: bytes) -> int:
    """Return the selector byte following the response-framing header."""
    return packet[4]


def is_datagram_transport(transport: object) -> TypeGuard[asyncio.DatagramTransport]:
    """Return whether the transport supports datagram sends.

    Python 3.11's selector datagram transport does not subclass
    :class:`asyncio.DatagramTransport`, so check its base and ``sendto`` instead.
    """
    return isinstance(transport, asyncio.BaseTransport) and callable(
        getattr(transport, "sendto", None),
    )


class FakeDatagramTransport(asyncio.DatagramTransport):
    """Minimal datagram transport stub for deterministic callback tests."""

    def __init__(self, *, on_close: Callable[[], None] | None = None) -> None:
        """Initialize an empty fake transport."""
        super().__init__()
        self.sent: list[tuple[bytes, Address]] = []
        self.close_count = 0
        self.closed = False
        self.close_event = asyncio.Event()
        self.on_close = on_close

    def sendto(
        self,
        data: bytes | bytearray | memoryview,
        addr: object = None,
    ) -> None:
        """Record a datagram send."""
        assert isinstance(addr, tuple)
        self.sent.append((bytes(data), cast(Address, addr)))

    def close(self) -> None:
        """Record close and optionally notify the attached protocol."""
        self.close_count += 1
        self.closed = True
        self.close_event.set()
        if self.on_close is not None:
            self.on_close()


class UdpServer(asyncio.DatagramProtocol):
    """Loopback UDP server recording datagrams and optionally responding."""

    def __init__(
        self,
        handler: Callable[[UdpServer, bytes, Address], None] | None = None,
    ) -> None:
        """Initialize the server with an optional response handler."""
        self.handler = handler
        self.received: asyncio.Queue[tuple[bytes, Address]] = asyncio.Queue()
        self.transport: asyncio.DatagramTransport | None = None
        self.host = ""
        self.port = 0

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        """Record the bound transport and socket address."""
        assert is_datagram_transport(transport)
        self.transport = transport
        sockname = transport.get_extra_info("sockname")
        self.host = sockname[0]
        self.port = sockname[1]

    def datagram_received(self, data: bytes, addr: Address) -> None:
        """Queue the datagram and invoke the handler if present."""
        self.received.put_nowait((bytes(data), addr))
        if self.handler is not None:
            self.handler(self, bytes(data), addr)

    @property
    def address(self) -> tuple[str, int]:
        """Return the server's two-tuple host and port."""
        return (self.host, self.port)

    async def recv(self, limit: float = 1.0) -> tuple[bytes, Address]:
        """Wait for and return the next received datagram."""
        return await asyncio.wait_for(self.received.get(), limit)

    def send(self, data: bytes, addr: Address) -> None:
        """Send a datagram to the given client address."""
        assert self.transport is not None
        self.transport.sendto(data, addr)


@asynccontextmanager
async def udp_server(
    handler: Callable[[UdpServer, bytes, Address], None] | None = None,
    *,
    family: socket.AddressFamily = socket.AF_INET,
    host: str | None = None,
) -> AsyncGenerator[UdpServer]:
    """Run a loopback UDP server bound to an ephemeral port."""
    if host is None:
        host = "::1" if family == socket.AF_INET6 else "127.0.0.1"
    loop = asyncio.get_running_loop()
    server = UdpServer(handler)
    transport, _ = await loop.create_datagram_endpoint(
        lambda: server,
        local_addr=(host, 0),
        family=family,
    )
    assert is_datagram_transport(transport)
    try:
        yield server
    finally:
        transport.close()


async def wait_until(predicate: Callable[[], bool], limit: float = 1.0) -> None:
    """Yield to the event loop until predicate becomes true."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + limit
    while not predicate():
        if loop.time() >= deadline:
            raise TimeoutError("Condition was not met before timeout")
        await asyncio.sleep(0)
