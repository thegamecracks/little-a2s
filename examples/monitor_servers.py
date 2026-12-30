"""Query several A2S servers concurrently with shared IPv4 and IPv6 clients."""

import asyncio
import ipaddress
import sys
from contextlib import AsyncExitStack

from little_a2s import AsyncA2S, Error

SERVERS: tuple[tuple[str, int], ...] = (
    ("127.0.0.1", 27015),
    ("::1", 27015),
)
TIMEOUT_SECONDS = 2.0


async def query_server(
    clients: dict[int, AsyncA2S],
    host: str,
    port: int,
) -> None:
    """Query one server and print its status or failure."""
    client = clients[ipaddress.ip_address(host).version]
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            info = await client.info((host, port))
            players = await client.players((host, port))
    except (Error, OSError, TimeoutError) as e:
        print(f"{host}:{port} failed: {type(e).__name__}: {e}", file=sys.stderr)
        return

    print(
        f"{host}:{port} {info.name!r}: "
        f"{info.players}/{info.max_players} players, "
        f"{len(players.players)} player records",
    )


async def main() -> None:
    """Open one client per required address family and query every server."""
    families = {ipaddress.ip_address(host).version for host, _ in SERVERS}
    clients: dict[int, AsyncA2S] = {}

    async with AsyncExitStack() as stack:
        if 4 in families:
            clients[4] = await stack.enter_async_context(AsyncA2S.from_ipv4())
        if 6 in families:
            clients[6] = await stack.enter_async_context(AsyncA2S.from_ipv6())

        async with asyncio.TaskGroup() as tasks:
            for host, port in SERVERS:
                tasks.create_task(query_server(clients, host, port))


if __name__ == "__main__":
    asyncio.run(main())
