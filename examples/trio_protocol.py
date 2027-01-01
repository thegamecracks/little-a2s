"""Query a server with Trio using the Sans-I/O protocol.

Install the dependencies with ``python -m pip install little-a2s trio`` and run
this script with ``python trio_protocol.py``.
"""

from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from typing import Self

import trio

from little_a2s import (
    A2SClientProtocol,
    ClientEvent,
    ClientEventChallenge,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
    ClientPacket,
)

HOST = "127.0.0.1"
PORT = 27015


class TooManyChallengesError(Exception):
    """Raised when the server keeps responding with challenges."""


class TrioA2S:
    """A Trio A2S client backed by :class:`~little_a2s.A2SClientProtocol`.

    The constructor accepts a connected Trio UDP socket, which the caller owns
    and closes. Use :meth:`from_addr` if you want the client to resolve and
    manage the socket for you.
    """

    def __init__(self, sock: trio.socket.SocketType) -> None:
        """Initialize the client with an already-connected UDP socket."""
        self._sock = sock
        self._protocol = A2SClientProtocol()
        self._lock = trio.Lock()

    @classmethod
    @asynccontextmanager
    async def from_addr(
        cls,
        host: str,
        port: int,
        *,
        prefer_ipv4: bool = True,
    ) -> AsyncGenerator[Self, None]:
        """Resolve an address and yield a client with a managed UDP socket.

        This prefers IPv4 results when available and falls back to IPv6 when no
        IPv4 address is returned.
        """
        addresses = await trio.socket.getaddrinfo(
            host,
            port,
            type=trio.socket.SOCK_DGRAM,
            proto=trio.socket.IPPROTO_UDP,
        )
        if prefer_ipv4:
            addresses.sort(key=lambda address: address[0] != trio.socket.AF_INET)

        family, type_, proto, _, sockaddr = addresses[0]
        with trio.socket.socket(family, type_, proto) as sock:
            await sock.connect(sockaddr)
            yield cls(sock)

    async def info(self) -> ClientEventInfo:
        """Request the server's information."""
        event = await self._send_or_challenge(self._protocol.info)
        assert isinstance(event, ClientEventInfo)

        return event

    async def players(self) -> ClientEventPlayers:
        """Request the server's player list."""
        event = await self._send_or_challenge(self._protocol.players)
        assert isinstance(event, ClientEventPlayers)

        return event

    async def rules(self) -> ClientEventRules:
        """Request the server's rules."""
        event = await self._send_or_challenge(self._protocol.rules)
        assert isinstance(event, ClientEventRules)

        return event

    async def _send_or_challenge(
        self,
        request: Callable[[], ClientPacket],
    ) -> ClientEvent:
        """Send a request and retry up to 3 times when challenged."""
        event = await self._send(request())

        remaining = 3
        while remaining > 0 and isinstance(event, ClientEventChallenge):
            # Servers usually challenge the first request and want us to send
            # a specific number back to pass it, so we re-build the packet and
            # send again.
            event = await self._send(request())
            remaining -= 1

        if isinstance(event, ClientEventChallenge):
            raise TooManyChallengesError

        return event

    async def _send(self, packet: ClientPacket) -> ClientEvent:
        """Send one packet and receive one event from the protocol."""
        async with self._lock:
            await self._sock.send(bytes(packet))

            events = self._protocol.events_received()
            while not events:
                # For large payloads, the server can send a multipart response.
                # Keep reading datagrams until the protocol successfully parses
                # an event.
                data = await self._sock.recv(65535)
                self._protocol.receive_datagram(data)
                events = self._protocol.events_received()

            assert len(events) == 1
            return events[0]


async def main() -> None:
    """Query the configured server and print a summary."""
    with trio.fail_after(3):
        async with TrioA2S.from_addr(HOST, PORT) as a2s:
            info = await a2s.info()
            players = await a2s.players()
            rules = await a2s.rules()

    print(f"{info.name} on {info.map}")
    print(f"{info.players}/{info.max_players} players ({info.bots} bots) in {info.game}")

    for player in players.players:
        print(f"- {player.name or '(unnamed)'}: score {player.score}, {player.duration:.0f}s")

    print(f"{len(rules.rules)} rules")


if __name__ == "__main__":
    trio.run(main)
