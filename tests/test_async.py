"""Conformance tests for the asynchronous A2S clients."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import struct
from collections.abc import AsyncIterator

import pytest

from little_a2s import (
    A2SClientProtocol,
    AsyncA2S,
    AsyncA2SGoldsource,
    ChallengeError,
    ClientEvent,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
    ClientPacketInfo,
    ClientPacketPlayers,
    ClientPacketRules,
    PayloadError,
)
from tests._async_helpers import (
    FakeDatagramTransport,
    UdpServer,
    challenge_payload,
    goldsource_info_payload,
    goldsource_multipart,
    is_datagram_transport,
    players_payload,
    request_challenge,
    request_selector,
    rules_payload,
    simple,
    source_info_payload,
    source_multipart,
    udp_server,
    wait_until,
)

Address = tuple[str, int] | tuple[str, int, int, int]


class _FailingCloseTransport(FakeDatagramTransport):
    """Fake transport whose close() raises the configured exception."""

    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self.exc = exc

    def close(self) -> None:
        self.close_count += 1
        self.closed = True
        self.close_event.set()
        raise self.exc


class _FailingSendTransport(FakeDatagramTransport):
    """Fake transport whose sendto() raises the configured exception."""

    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self.exc = exc

    def sendto(
        self,
        data: bytes | bytearray | memoryview,
        addr: object = None,
    ) -> None:
        del data, addr
        raise self.exc


@pytest.fixture(autouse=True)
async def _cancel_lingering_tasks() -> AsyncIterator[None]:
    """Cancel tasks left pending by a failing assertion."""
    yield
    current = asyncio.current_task()
    tasks = [task for task in asyncio.all_tasks() if task is not current and not task.done()]
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


async def _connected_fake_client(
    remote: Address | None = ("127.0.0.1", 27015),
) -> tuple[AsyncA2S, FakeDatagramTransport]:
    """Create and start a client backed by a fake datagram transport."""
    transport = FakeDatagramTransport()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address | None:
        target.connection_made(transport)
        return remote

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    await client.start()
    return client, transport


def test_async_client_can_be_constructed_outside_event_loop() -> None:
    """Constructing AsyncA2S outside a running loop is permitted."""

    async def connector(client: AsyncA2S) -> None:
        return None

    client = AsyncA2S(connector)
    assert isinstance(client, AsyncA2S)


async def test_operations_from_different_loop_raise_runtime_error() -> None:
    """Operations invoked from a loop other than the start loop fail."""
    client, transport = await _connected_fake_client()

    def run_in_other_loop() -> object:
        other_loop = asyncio.new_event_loop()
        try:
            return other_loop.run_until_complete(asyncio.wait_for(client.info(), 0.2))
        finally:
            other_loop.close()

    with pytest.raises(RuntimeError):
        await asyncio.to_thread(run_in_other_loop)
    await client.close()
    assert transport.closed


async def test_start_awaits_connector_once_and_uses_transport() -> None:
    """start() awaits the connector once and records its transport and address."""
    calls = 0

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        server.send(simple(source_info_payload(name="Connected")), addr)

    async with udp_server(handler) as server:
        client: AsyncA2S

        async def connector(target: AsyncA2S) -> Address:
            nonlocal calls
            calls += 1
            loop = asyncio.get_running_loop()
            transport, _ = await loop.create_datagram_endpoint(
                lambda: target,
                remote_addr=server.address,
            )
            assert is_datagram_transport(transport)
            return server.address

        client = AsyncA2S(connector)
        await client.start()
        assert calls == 1
        assert client.transport is not None
        event = await asyncio.wait_for(client.info(), 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Connected"
        await client.close()
        assert calls == 1


async def test_start_connector_none_means_unconnected() -> None:
    """A connector returning None creates an unconnected default state."""
    holder: dict[str, asyncio.DatagramTransport] = {}

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        server.send(simple(source_info_payload(name="Explicit")), addr)

    async with udp_server(handler) as server:
        client: AsyncA2S

        async def connector(target: AsyncA2S) -> None:
            loop = asyncio.get_running_loop()
            transport, _ = await loop.create_datagram_endpoint(
                lambda: target,
                local_addr=("127.0.0.1", 0),
            )
            assert is_datagram_transport(transport)
            holder["transport"] = transport

        client = AsyncA2S(connector)
        await client.start()
        assert client.transport is holder["transport"]
        with pytest.raises(TypeError):
            await client.info()
        event = await asyncio.wait_for(client.info(server.address), 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Explicit"
        await client.close()


async def test_start_rolls_back_transport_after_connector_exception() -> None:
    """A failing connector closes established transport and allows later start."""
    first = FakeDatagramTransport()
    second = FakeDatagramTransport()
    calls = 0
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address | None:
        nonlocal calls
        calls += 1
        if calls == 1:
            target.connection_made(first)
            raise ValueError("connector failed")
        target.connection_made(second)
        return None

    client = AsyncA2S(connector)
    second.on_close = lambda: client.connection_lost(None)
    with pytest.raises(ValueError, match="connector failed"):
        await client.start()
    assert calls == 1
    assert first.closed
    with pytest.raises(RuntimeError):
        _ = client.transport

    await client.start()
    assert calls == 2
    assert client.transport is second
    await client.close()


async def test_start_timeout_rolls_back_transport_and_allows_restart() -> None:
    """A timed-out start closes its transport and leaves the client unstarted."""
    first = FakeDatagramTransport()
    second = FakeDatagramTransport()
    entered = asyncio.Event()
    release = asyncio.Event()
    attempts = 0
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address | None:
        nonlocal attempts
        attempts += 1
        target.connection_made(first if attempts == 1 else second)

        if attempts == 1:
            entered.set()
            await release.wait()

        return None

    client = AsyncA2S(connector)
    second.on_close = lambda: client.connection_lost(None)

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05):
            await client.start()

    assert entered.is_set()
    assert attempts == 1
    assert first.closed
    assert await client.close() is None

    await client.start()
    assert attempts == 2
    assert client.transport is second
    await client.close()


async def test_start_propagates_connector_error_when_rollback_close_fails() -> None:
    """A rollback close failure is swallowed and the connector error propagates."""
    first = _FailingCloseTransport(OSError("close failed"))
    second = FakeDatagramTransport()
    calls = 0
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            target.connection_made(first)
            raise ValueError("connector failed")
        target.connection_made(second)

    client = AsyncA2S(connector)
    second.on_close = lambda: client.connection_lost(None)
    with pytest.raises(ValueError, match="connector failed"):
        await client.start()
    assert calls == 1
    assert first.closed
    with pytest.raises(RuntimeError):
        _ = client.transport

    await client.start()
    assert calls == 2
    assert client.transport is second
    await client.close()


async def test_start_without_transport_raises_runtime_error() -> None:
    """A connector returning without connection_made leaves the client unstarted."""
    transport = FakeDatagramTransport()
    calls = 0
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address | None:
        nonlocal calls
        calls += 1
        if calls == 1:
            return ("127.0.0.1", 27015)
        target.connection_made(transport)
        return None

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    with pytest.raises(RuntimeError):
        await client.start()
    assert calls == 1
    with pytest.raises(RuntimeError):
        _ = client.transport

    await client.start()
    assert client.transport is transport
    assert calls == 2
    await client.close()


async def test_start_twice_raises_runtime_error() -> None:
    """Starting an already-started client raises RuntimeError."""
    client, _ = await _connected_fake_client()
    with pytest.raises(RuntimeError):
        await client.start()
    await client.close()


async def test_async_context_manager_starts_and_returns_client() -> None:
    """Entering the async context manager calls start() once and returns the client."""
    transport = FakeDatagramTransport()
    calls = 0
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        nonlocal calls
        calls += 1
        target.connection_made(transport)

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    async with client as entered:
        assert entered is client
        assert calls == 1
        assert client.transport is transport
    assert await client.close() is None
    assert transport.closed


async def test_from_addr_prefers_ipv4_and_connects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """from_addr chooses the first IPv4 result when preferred."""

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        server.send(simple(source_info_payload(name="Preferred")), addr)

    async with udp_server(handler) as server:

        def fake_getaddrinfo(
            host: str,
            port: int,
            *args: object,
            **kwargs: object,
        ) -> list[tuple[int, int, int, str, Address]]:
            return [
                (
                    socket.AF_INET6,
                    socket.SOCK_DGRAM,
                    socket.IPPROTO_UDP,
                    "",
                    ("::1", port, 0, 0),
                ),
                (
                    socket.AF_INET,
                    socket.SOCK_DGRAM,
                    socket.IPPROTO_UDP,
                    "",
                    ("127.0.0.1", port),
                ),
            ]

        monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
        client = AsyncA2S.from_addr("example.invalid", server.port, prefer_ipv4=True)
        await client.start()
        peername = client.transport.get_extra_info("peername")
        assert peername[0] == "127.0.0.1"
        assert peername[1] == server.port
        event = await asyncio.wait_for(client.info(), 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Preferred"
        await client.close()


async def test_from_addr_falls_back_when_no_ipv4_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """from_addr uses the first result when no IPv4 result exists."""
    async with udp_server() as server:

        def fake_getaddrinfo(
            host: str,
            port: int,
            *args: object,
            **kwargs: object,
        ) -> list[tuple[int, int, int, str, Address]]:
            return [
                (
                    socket.AF_INET6,
                    socket.SOCK_DGRAM,
                    socket.IPPROTO_UDP,
                    "",
                    ("::1", port, 0, 0),
                ),
            ]

        monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
        client = AsyncA2S.from_addr("example.invalid", server.port, prefer_ipv4=True)
        await client.start()
        peername = client.transport.get_extra_info("peername")
        assert peername[0] == "::1"
        await client.close()


async def test_from_addr_prefer_ipv4_false_uses_first_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """from_addr with prefer_ipv4=False uses the first address result."""
    async with udp_server() as server:

        def fake_getaddrinfo(
            host: str,
            port: int,
            *args: object,
            **kwargs: object,
        ) -> list[tuple[int, int, int, str, Address]]:
            return [
                (
                    socket.AF_INET6,
                    socket.SOCK_DGRAM,
                    socket.IPPROTO_UDP,
                    "",
                    ("::1", port, 0, 0),
                ),
                (
                    socket.AF_INET,
                    socket.SOCK_DGRAM,
                    socket.IPPROTO_UDP,
                    "",
                    ("127.0.0.1", port),
                ),
            ]

        monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
        client = AsyncA2S.from_addr("example.invalid", server.port, prefer_ipv4=False)
        await client.start()
        peername = client.transport.get_extra_info("peername")
        assert peername[0] == "::1"
        await client.close()


async def test_from_addr_no_results_raises_os_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """from_addr raises OSError when resolution returns no addresses."""
    async with udp_server() as server:

        def fake_getaddrinfo(
            host: str,
            port: int,
            *args: object,
            **kwargs: object,
        ) -> list[tuple[int, int, int, str, Address]]:
            return []

        monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
        client = AsyncA2S.from_addr("example.invalid", server.port)
        try:
            await client.start()
        except OSError:
            pass
        else:
            pytest.fail("start() did not raise OSError")


async def test_from_addr_has_no_internal_request_timeout() -> None:
    """A request on a from_addr client waits until externally timed out."""
    async with udp_server() as server:
        client = AsyncA2S.from_addr("127.0.0.1", server.port)
        await client.start()
        task = asyncio.create_task(client.info())
        await server.recv()
        await asyncio.sleep(0.15)
        assert not task.done()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await client.close()


async def test_from_ipv4_creates_unconnected_ephemeral_endpoint() -> None:
    """from_ipv4 binds an ephemeral IPv4 endpoint requiring numeric addresses."""

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        server.send(simple(source_info_payload(name="IPv4")), addr)

    async with udp_server(handler) as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        sockname = client.transport.get_extra_info("sockname")
        assert ipaddress.ip_address(sockname[0]).version == 4
        assert sockname[1] > 0
        with pytest.raises(TypeError):
            await client.info()

        event = await asyncio.wait_for(client.info(server.address), 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "IPv4"

        with pytest.raises((TypeError, ValueError)):
            await asyncio.wait_for(
                client.info(("localhost", server.port)),
                0.5,
            )
        await client.close()


async def test_from_ipv6_creates_unconnected_ephemeral_endpoint() -> None:
    """from_ipv6 binds an ephemeral IPv6 endpoint accepting two/four-tuples."""

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        server.send(simple(source_info_payload(name="IPv6")), addr)

    async with udp_server(handler, family=socket.AF_INET6) as server:
        client = AsyncA2S.from_ipv6()
        await client.start()
        sockname = client.transport.get_extra_info("sockname")
        assert ipaddress.ip_address(sockname[0]).version == 6
        assert sockname[1] > 0
        with pytest.raises(TypeError):
            await client.info()

        first = await asyncio.wait_for(client.info(("::1", server.port)), 1.0)
        second = await asyncio.wait_for(client.info(("::1", server.port, 0, 0)), 1.0)
        assert isinstance(first, ClientEventInfo)
        assert isinstance(second, ClientEventInfo)
        assert first.name == "IPv6"
        assert second.name == "IPv6"
        await client.close()


async def test_unconnected_ipv6_identity_ignores_flowinfo_and_scopeid() -> None:
    """IPv6 address identity canonicalizes away flow-info and scope-id."""
    client, transport = await _connected_fake_client(remote=None)
    try:
        task = asyncio.create_task(client.info(("::1", 27015, 5, 7)))
        await wait_until(lambda: len(transport.sent) == 1)
        assert transport.sent[0][1] == ("::1", 27015, 5, 7)
        client.datagram_received(
            simple(source_info_payload(name="Canonical")),
            ("::1", 27015, 0, 0),
        )
        event = await asyncio.wait_for(task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Canonical"

        second_task = asyncio.create_task(client.info(("::1", 27015)))
        await wait_until(lambda: len(transport.sent) == 2)
        client.datagram_received(
            simple(source_info_payload(name="TwoTuple")),
            ("::1", 27015, 9, 3),
        )
        second = await asyncio.wait_for(second_task, 1.0)
        assert isinstance(second, ClientEventInfo)
        assert second.name == "TwoTuple"
    finally:
        await client.close()


async def test_unconnected_rejects_invalid_address_forms() -> None:
    """Unconnected async clients reject invalid address forms before sending."""
    client, transport = await _connected_fake_client(remote=None)
    try:
        invalid_addresses = [
            "127.0.0.1:27015",
            (),
            ("127.0.0.1",),
            (123, 27015),
            ("127.0.0.1", "not-a-port"),
            ("127.0.0.1", 65536),
            ("127.0.0.1", 27015, 0),
            ("127.0.0.1", 27015, 0, 0),
            ("::1", 27015, "not-an-int", 0),
            ("::1", 27015, 0, "not-an-int"),
            ("::1", 27015, -1, 0),
            ("::1", 27015, 0, 0x100000000),
        ]
        for addr in invalid_addresses:
            with pytest.raises((TypeError, ValueError)):
                await client.info(addr)  # ty: ignore[no-matching-overload]
        assert transport.sent == []
    finally:
        await client.close()


async def test_transport_property_before_connection_and_after_connection_lost() -> None:
    """The transport property raises before start and after connection_lost."""
    transport = FakeDatagramTransport()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address:
        target.connection_made(transport)
        return ("127.0.0.1", 27015)

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    with pytest.raises(RuntimeError):
        _ = client.transport
    await client.start()
    assert client.transport is transport
    client.connection_lost(None)
    transport.on_close = None
    with pytest.raises(RuntimeError):
        _ = client.transport
    assert await client.close() is None


async def test_transport_cleared_after_clean_close() -> None:
    """A clean close clears the transport reference."""
    async with udp_server():
        client = AsyncA2S.from_ipv4()
        await client.start()
        assert client.transport is not None
        await client.close()
        with pytest.raises(RuntimeError):
            _ = client.transport
        assert await client.close() is None


async def test_close_before_start_and_repeated_close_return_none() -> None:
    """The close method is idempotent before start and after close."""
    transport = FakeDatagramTransport()
    calls = 0
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        nonlocal calls
        calls += 1
        target.connection_made(transport)

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    assert await client.close() is None
    assert calls == 0
    assert not transport.closed

    await client.start()
    assert await client.close() is None
    assert await client.close() is None


async def test_clean_close_fails_active_and_queued_requests_with_connection_error() -> None:
    """A clean close fails active and queued requests with ConnectionError."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        active = asyncio.create_task(client.info(server.address))
        await server.recv()
        queued = asyncio.create_task(client.info(server.address))
        await asyncio.sleep(0.02)
        await client.close()
        for task in (active, queued):
            with pytest.raises(ConnectionError):
                await asyncio.wait_for(task, 1.0)


async def test_clean_connection_lost_none_fails_pending_requests() -> None:
    """connection_lost(None) fails active and queued requests with ConnectionError."""
    client, transport = await _connected_fake_client()
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    queued = asyncio.create_task(client.info())
    await asyncio.sleep(0.02)
    client.connection_lost(None)
    transport.on_close = None
    for task in (active, queued):
        with pytest.raises(ConnectionError):
            await asyncio.wait_for(task, 1.0)
    with pytest.raises(RuntimeError):
        _ = client.transport
    assert await asyncio.wait_for(client.close(), 1.0) is None
    assert await client.close() is None


async def test_connection_lost_exception_fails_pending_and_reraised_once() -> None:
    """Transport loss exception reaches pending requests and only the first close."""
    client, transport = await _connected_fake_client()
    loss = ConnectionResetError("transport lost")
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    queued = asyncio.create_task(client.info())
    await asyncio.sleep(0.02)
    client.connection_lost(loss)
    transport.on_close = None
    for task in (active, queued):
        with pytest.raises(ConnectionResetError) as excinfo:
            await asyncio.wait_for(task, 1.0)
        assert excinfo.value is loss
    with pytest.raises(ConnectionResetError) as excinfo:
        await asyncio.wait_for(client.close(), 1.0)
    assert excinfo.value is loss
    assert await client.close() is None


async def test_request_methods_before_start_raise_runtime_error() -> None:
    """Request methods before start raise RuntimeError."""
    calls = 0

    async def connector(target: AsyncA2S) -> None:
        nonlocal calls
        calls += 1

    client = AsyncA2S(connector)
    for method_name in ("info", "players", "rules"):
        method = getattr(client, method_name)
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(method(("127.0.0.1", 27015)), 0.5)
    assert calls == 0


async def test_requests_after_close_before_reset_raise_runtime_error() -> None:
    """Request methods after close raise RuntimeError."""
    client, _ = await _connected_fake_client()
    await client.close()
    for method_name in ("info", "players", "rules"):
        method = getattr(client, method_name)
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(method(), 0.2)


async def test_while_closing_request_raises_runtime_error() -> None:
    """Request methods invoked while close is in progress raise RuntimeError."""
    transport = FakeDatagramTransport()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address:
        target.connection_made(transport)
        return ("127.0.0.1", 27015)

    client = AsyncA2S(connector)
    await client.start()
    close_task = asyncio.create_task(client.close())
    await asyncio.wait_for(transport.close_event.wait(), 1.0)
    for method_name in ("info", "players", "rules"):
        method = getattr(client, method_name)
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(method(), 0.2)
    client.connection_lost(None)
    await asyncio.wait_for(close_task, 1.0)


async def test_context_manager_reset_even_when_close_raises() -> None:
    """Context exit resets state even when close re-raises transport loss."""
    transport = FakeDatagramTransport()
    loss = ConnectionResetError("transport lost")
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address:
        target.connection_made(transport)
        return ("127.0.0.1", 27015)

    client = AsyncA2S(connector)
    with pytest.raises(ConnectionResetError) as excinfo:
        async with client:
            client.connection_lost(loss)
    assert excinfo.value is loss
    assert await client.close() is None
    with pytest.raises(RuntimeError):
        await client.start()
    for method_name in ("info", "players", "rules"):
        method = getattr(client, method_name)
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(method(), 0.5)


async def test_context_manager_resets_state_on_normal_exit() -> None:
    """A client is not reusable after its context manager exits."""
    transport = FakeDatagramTransport()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        target.connection_made(transport)

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    async with client:
        pass
    assert await client.close() is None
    with pytest.raises(RuntimeError):
        await client.start()
    with pytest.raises(RuntimeError):
        await asyncio.wait_for(client.info(("127.0.0.1", 27015)), 0.5)


async def test_request_methods_send_packets_and_wait_for_events() -> None:
    """info, players, and rules send their packets and return matching events."""
    seen: list[bytes] = []

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        seen.append(data)
        selector = request_selector(data)
        if selector == 0x54:
            server.send(simple(source_info_payload(name="Info")), addr)
        elif selector == 0x55:
            server.send(simple(players_payload([(2, "Bob", 9, 4.5)])), addr)
        elif selector == 0x56:
            server.send(simple(rules_payload([(b"sv_gravity", b"800")])), addr)

    async with udp_server(handler) as server:
        client = AsyncA2S.from_addr("127.0.0.1", server.port)
        async with client:
            info_event = await asyncio.wait_for(client.info(), 1.0)
            players_event = await asyncio.wait_for(client.players(), 1.0)
            rules_event = await asyncio.wait_for(client.rules(), 1.0)

        assert isinstance(info_event, ClientEventInfo)
        assert info_event.name == "Info"
        assert isinstance(players_event, ClientEventPlayers)
        assert len(players_event) == 1
        assert players_event[0].name == "Bob"
        assert players_event[0].score == 9
        assert isinstance(rules_event, ClientEventRules)
        assert rules_event.rules == {b"sv_gravity": b"800"}
        assert seen == [
            bytes(ClientPacketInfo()),
            bytes(ClientPacketPlayers()),
            bytes(ClientPacketRules()),
        ]


async def test_connected_client_forbids_explicit_address() -> None:
    """A connected client rejects an explicit addr argument with TypeError."""
    async with udp_server() as server:
        client = AsyncA2S.from_addr("127.0.0.1", server.port)
        async with client:
            for method_name in ("info", "players", "rules"):
                method = getattr(client, method_name)
                with pytest.raises(TypeError):
                    await method(server.address)


async def test_unconnected_client_requires_explicit_address() -> None:
    """An unconnected client requires an explicit addr argument."""
    client = AsyncA2S.from_ipv4()
    await client.start()
    for method_name in ("info", "players", "rules"):
        method = getattr(client, method_name)
        with pytest.raises(TypeError):
            await method()
    await client.close()


async def test_goldsource_info_waits_for_goldsource_event() -> None:
    """Goldsource info() waits for ClientEventGoldsourceInfo and forbids addr."""

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        server.send(simple(goldsource_info_payload(name="GS")), addr)

    async with udp_server(handler) as server:
        client = AsyncA2SGoldsource.from_addr("127.0.0.1", server.port)
        async with client:
            event = await asyncio.wait_for(client.info(), 1.0)
            assert isinstance(event, ClientEventGoldsourceInfo)
            assert event.name == "GS"
            with pytest.raises(TypeError):
                await client.info(server.address)


async def test_goldsource_client_uses_goldsource_multipart_framing() -> None:
    """Goldsource multipart responses assemble through the Goldsource client."""

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        payload = goldsource_info_payload(name="GS Multipart")
        for datagram in goldsource_multipart([payload[:10], payload[10:]]):
            server.send(datagram, addr)

    async with udp_server(handler) as server:
        client = AsyncA2SGoldsource.from_addr("127.0.0.1", server.port)
        async with client:
            event = await asyncio.wait_for(client.info(), 1.0)
            assert isinstance(event, ClientEventGoldsourceInfo)
            assert event.name == "GS Multipart"


async def test_unknown_address_datagrams_ignored_completely() -> None:
    """Datagrams from an address with no protocol instance are ignored."""
    async with udp_server() as server_a, udp_server() as server_b:
        client = AsyncA2S.from_ipv4()
        await client.start()

        task_a = asyncio.create_task(client.info(server_a.address))
        request_a, client_addr = await server_a.recv()
        assert request_challenge(request_a) == -1
        server_a.send(simple(source_info_payload(name="A")), client_addr)
        event_a = await asyncio.wait_for(task_a, 1.0)
        assert isinstance(event_a, ClientEventInfo)
        assert event_a.name == "A"

        server_b.send(simple(challenge_payload(111)), client_addr)
        await asyncio.sleep(0.05)

        task_b = asyncio.create_task(client.info(server_b.address))
        request_b, client_addr_b = await server_b.recv()
        assert request_challenge(request_b) == -1
        server_b.send(simple(source_info_payload(name="B")), client_addr_b)
        event_b = await asyncio.wait_for(task_b, 1.0)
        assert isinstance(event_b, ClientEventInfo)
        assert event_b.name == "B"
        await client.close()


async def test_invalid_source_address_datagrams_ignored() -> None:
    """Datagrams with invalid source addresses are ignored without errors."""
    client, transport = await _connected_fake_client()
    addr = ("127.0.0.1", 27015)
    try:
        active = asyncio.create_task(client.info())
        await wait_until(lambda: len(transport.sent) == 1)
        invalid_addresses = [
            "not-an-address",
            (),
            ("127.0.0.1", "not-a-port"),
            ("127.0.0.1", 27015, 0, 0),
            ("not-an-ip", 27015),
        ]
        for invalid_addr in invalid_addresses:
            client.datagram_received(
                simple(source_info_payload(name="Bad")),
                invalid_addr,  # ty: ignore[invalid-argument-type]
            )
        await asyncio.sleep(0)
        assert not active.done()

        client.datagram_received(simple(source_info_payload(name="Good")), addr)
        event = await asyncio.wait_for(active, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Good"
    finally:
        await client.close()


async def test_duplicate_target_response_is_ignored() -> None:
    """A late duplicate target response does not replace the first response."""
    client, transport = await _connected_fake_client()
    addr = ("127.0.0.1", 27015)
    try:
        task = asyncio.create_task(client.info())
        await wait_until(lambda: len(transport.sent) == 1)
        client.datagram_received(simple(source_info_payload(name="First")), addr)
        client.datagram_received(simple(source_info_payload(name="Second")), addr)
        event = await asyncio.wait_for(task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "First"
    finally:
        await client.close()


async def test_known_address_datagrams_processed_while_idle() -> None:
    """Challenges from a known idle address update state; malformed ones are ignored."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()

        first = asyncio.create_task(client.info(server.address))
        request, client_addr = await server.recv()
        assert request_challenge(request) == -1
        server.send(simple(source_info_payload(name="First")), client_addr)
        await asyncio.wait_for(first, 1.0)

        server.send(simple(challenge_payload(12345)), client_addr)
        await asyncio.sleep(0.05)

        second = asyncio.create_task(client.info(server.address))
        request2, client_addr2 = await server.recv()
        assert request_challenge(request2) == 12345
        server.send(simple(source_info_payload(name="Second")), client_addr2)
        await asyncio.wait_for(second, 1.0)

        server.send(b"\x00", client_addr)
        await asyncio.sleep(0.05)

        third = asyncio.create_task(client.info(server.address))
        request3, client_addr3 = await server.recv()
        assert request_challenge(request3) == 12345
        server.send(simple(source_info_payload(name="Third")), client_addr3)
        event3 = await asyncio.wait_for(third, 1.0)
        assert isinstance(event3, ClientEventInfo)
        assert event3.name == "Third"
        await client.close()


async def test_unrelated_well_formed_event_ignored_while_waiting() -> None:
    """Non-challenge events that do not match a pending request are ignored."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        task = asyncio.create_task(client.info(server.address))
        _, client_addr = await server.recv()
        server.send(simple(players_payload([(0, "Other", 1, 1.0)])), client_addr)
        server.send(simple(rules_payload([(b"k", b"v")])), client_addr)
        server.send(simple(source_info_payload(name="AfterUnrelated")), client_addr)
        event = await asyncio.wait_for(task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "AfterUnrelated"
        await client.close()


async def test_request_waits_without_internal_timeout() -> None:
    """Requests wait indefinitely until a response, cancellation, or closure."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        task = asyncio.create_task(client.info(server.address))
        await server.recv()
        await asyncio.sleep(0.15)
        assert not task.done()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await client.close()


async def test_multipart_response_from_known_address_is_assembled() -> None:
    """Multiple datagrams from a known address are parsed and assembled."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        task = asyncio.create_task(client.info(server.address))
        _, client_addr = await server.recv()
        payload = source_info_payload(name="Multipart")
        for datagram in source_multipart([payload[:20], payload[20:]]):
            server.send(datagram, client_addr)
        event = await asyncio.wait_for(task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Multipart"
        await client.close()


async def test_challenge_state_isolated_per_address() -> None:
    """Each address has its own challenge state."""
    async with udp_server() as server_a, udp_server() as server_b:
        client = AsyncA2S.from_ipv4()
        await client.start()

        task_a = asyncio.create_task(client.info(server_a.address))
        request_a, addr_a = await server_a.recv()
        assert request_challenge(request_a) == -1
        server_a.send(simple(challenge_payload(100)), addr_a)
        retry_a, addr_a = await server_a.recv()
        assert request_challenge(retry_a) == 100
        server_a.send(simple(source_info_payload(name="A")), addr_a)
        event_a = await asyncio.wait_for(task_a, 1.0)
        assert isinstance(event_a, ClientEventInfo)
        assert event_a.name == "A"

        task_b = asyncio.create_task(client.info(server_b.address))
        request_b, addr_b = await server_b.recv()
        assert request_challenge(request_b) == -1
        server_b.send(simple(source_info_payload(name="B")), addr_b)
        event_b = await asyncio.wait_for(task_b, 1.0)
        assert isinstance(event_b, ClientEventInfo)
        assert event_b.name == "B"

        task_a2 = asyncio.create_task(client.info(server_a.address))
        request_a2, addr_a2 = await server_a.recv()
        assert request_challenge(request_a2) == 100
        server_a.send(simple(source_info_payload(name="A2")), addr_a2)
        event_a2 = await asyncio.wait_for(task_a2, 1.0)
        assert isinstance(event_a2, ClientEventInfo)
        assert event_a2.name == "A2"
        await client.close()


async def test_last_challenge_wins_and_is_not_scoped_by_packet_type() -> None:
    """Idle challenges update shared address state with the last one winning."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()

        first = asyncio.create_task(client.info(server.address))
        _, client_addr = await server.recv()
        server.send(simple(source_info_payload(name="First")), client_addr)
        await asyncio.wait_for(first, 1.0)

        server.send(simple(challenge_payload(10)), client_addr)
        await asyncio.sleep(0.05)
        server.send(simple(challenge_payload(20)), client_addr)
        await asyncio.sleep(0.05)

        players_task = asyncio.create_task(client.players(server.address))
        players_request, client_addr = await server.recv()
        assert request_challenge(players_request) == 20
        server.send(simple(players_payload()), client_addr)
        await asyncio.wait_for(players_task, 1.0)

        info_task = asyncio.create_task(client.info(server.address))
        info_request, client_addr = await server.recv()
        assert request_challenge(info_request) == 20
        server.send(simple(source_info_payload(name="Info")), client_addr)
        await asyncio.wait_for(info_task, 1.0)

        rules_task = asyncio.create_task(client.rules(server.address))
        rules_request, client_addr = await server.recv()
        assert request_challenge(rules_request) == 20
        server.send(simple(rules_payload()), client_addr)
        await asyncio.wait_for(rules_task, 1.0)
        await client.close()


async def test_requests_to_different_addresses_run_concurrently() -> None:
    """Requests to different addresses may be in flight at the same time."""
    async with udp_server() as server_a, udp_server() as server_b:
        client = AsyncA2S.from_ipv4()
        await client.start()
        task_a = asyncio.create_task(client.info(server_a.address))
        task_b = asyncio.create_task(client.info(server_b.address))
        _, addr_a = await server_a.recv()
        _, addr_b = await server_b.recv()
        server_a.send(simple(source_info_payload(name="A")), addr_a)
        server_b.send(simple(source_info_payload(name="B")), addr_b)
        event_a, event_b = await asyncio.wait_for(asyncio.gather(task_a, task_b), 1.0)
        assert isinstance(event_a, ClientEventInfo)
        assert isinstance(event_b, ClientEventInfo)
        assert event_a.name == "A"
        assert event_b.name == "B"
        await client.close()


async def test_different_event_types_run_concurrently_on_one_address() -> None:
    """Requests for different target event types run concurrently."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        info_task = asyncio.create_task(client.info(server.address))
        players_task = asyncio.create_task(client.players(server.address))
        request1, client_addr = await server.recv()
        request2, _ = await server.recv()
        selectors = {request_selector(request1), request_selector(request2)}
        assert selectors == {0x54, 0x55}
        server.send(simple(source_info_payload(name="Info")), client_addr)
        server.send(simple(players_payload([(0, "P", 1, 2.0)])), client_addr)
        info_event, players_event = await asyncio.wait_for(
            asyncio.gather(info_task, players_task),
            1.0,
        )
        assert isinstance(info_event, ClientEventInfo)
        assert isinstance(players_event, ClientEventPlayers)
        await client.close()


async def test_same_key_requests_queue_and_active_holds_key_during_retries() -> None:
    """Same-key requests queue while the active request holds the key."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        first_task = asyncio.create_task(client.info(server.address))
        request1, client_addr = await server.recv()
        assert request_challenge(request1) == -1

        second_task = asyncio.create_task(client.info(server.address))
        await asyncio.sleep(0.05)
        with pytest.raises(TimeoutError):
            await server.recv(0.05)

        server.send(simple(challenge_payload(42)), client_addr)
        request2, _ = await server.recv()
        assert request_challenge(request2) == 42
        with pytest.raises(TimeoutError):
            await server.recv(0.05)

        server.send(simple(source_info_payload(name="First")), client_addr)
        first_event = await asyncio.wait_for(first_task, 1.0)
        assert isinstance(first_event, ClientEventInfo)
        assert first_event.name == "First"

        request3, _ = await server.recv()
        assert request_challenge(request3) == 42
        server.send(simple(source_info_payload(name="Second")), client_addr)
        second_event = await asyncio.wait_for(second_task, 1.0)
        assert isinstance(second_event, ClientEventInfo)
        assert second_event.name == "Second"
        await client.close()


async def test_challenge_retries_all_active_requests_for_address() -> None:
    """A challenge retries every active awaiting request for that address."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        info_task = asyncio.create_task(client.info(server.address))
        players_task = asyncio.create_task(client.players(server.address))
        request1, client_addr = await server.recv()
        request2, _ = await server.recv()
        assert {request_selector(request1), request_selector(request2)} == {0x54, 0x55}
        assert request_challenge(request1) == -1
        assert request_challenge(request2) == -1

        server.send(simple(challenge_payload(99)), client_addr)
        retries = [await server.recv(), await server.recv()]
        assert {request_selector(data) for data, _ in retries} == {0x54, 0x55}
        assert all(request_challenge(data) == 99 for data, _ in retries)
        for data, addr in retries:
            if request_selector(data) == 0x54:
                server.send(simple(source_info_payload(name="Broadcast")), addr)
            else:
                server.send(simple(players_payload()), addr)

        info_event, players_event = await asyncio.wait_for(
            asyncio.gather(info_task, players_task),
            1.0,
        )
        assert isinstance(info_event, ClientEventInfo)
        assert isinstance(players_event, ClientEventPlayers)
        await client.close()


async def test_challenge_retries_only_matching_address_pending_requests() -> None:
    """A challenge retries only active requests for its source address."""
    client, transport = await _connected_fake_client(remote=None)
    addr_a = ("127.0.0.1", 27015)
    addr_b = ("127.0.0.1", 27016)
    try:
        task_a = asyncio.create_task(client.info(addr_a))
        task_b = asyncio.create_task(client.info(addr_b))
        await wait_until(lambda: len(transport.sent) == 2)
        client.datagram_received(simple(challenge_payload(42)), addr_a)
        await wait_until(lambda: len(transport.sent) == 3)
        assert transport.sent[-1][1] == addr_a
        assert request_challenge(transport.sent[-1][0]) == 42
        await asyncio.sleep(0.02)
        assert len(transport.sent) == 3

        client.datagram_received(simple(source_info_payload(name="A")), addr_a)
        client.datagram_received(simple(source_info_payload(name="B")), addr_b)
        event_a, event_b = await asyncio.wait_for(
            asyncio.gather(task_a, task_b),
            1.0,
        )
        assert isinstance(event_a, ClientEventInfo)
        assert isinstance(event_b, ClientEventInfo)
        assert event_a.name == "A"
        assert event_b.name == "B"
    finally:
        await client.close()


@pytest.mark.parametrize("method_name", ["info", "players", "rules"])
async def test_challenge_limit_three_sends_raises_challenge_error(
    method_name: str,
) -> None:
    """Three challenge responses exhaust the request and raise ChallengeError."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        task = asyncio.create_task(getattr(client, method_name)(server.address))
        expected_challenges = [-1, 100, 101]
        for index, expected in enumerate(expected_challenges):
            request, client_addr = await server.recv()
            assert request_challenge(request) == expected
            server.send(simple(challenge_payload(100 + index)), client_addr)

        with pytest.raises(ChallengeError):
            await asyncio.wait_for(task, 1.0)
        with pytest.raises(TimeoutError):
            await server.recv(0.1)
        await client.close()


async def test_target_and_challenge_in_same_batch_succeeds_and_updates_state() -> None:
    """A target event in the same processed batch succeeds and updates challenge."""
    client, transport = await _connected_fake_client(remote=None)
    try:
        address = ("127.0.0.1", 27015)
        task = asyncio.create_task(client.info(address))
        await wait_until(lambda: len(transport.sent) == 1)
        client.datagram_received(simple(challenge_payload(77)), address)
        client.datagram_received(simple(source_info_payload(name="Both")), address)
        event = await asyncio.wait_for(task, 0.5)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Both"

        next_task = asyncio.create_task(client.info(address))
        await wait_until(lambda: len(transport.sent) >= 2)
        assert request_challenge(transport.sent[-1][0]) == 77
        client.datagram_received(simple(source_info_payload(name="Next")), address)
        next_event = await asyncio.wait_for(next_task, 1.0)
        assert isinstance(next_event, ClientEventInfo)
        assert next_event.name == "Next"
    finally:
        await client.close()


async def test_malformed_datagram_fails_active_requests_and_queued_proceeds() -> None:
    """Malformed data fails active requests with one PayloadError instance."""
    async with udp_server() as server_a, udp_server() as server_b:
        client = AsyncA2S.from_ipv4()
        await client.start()
        info_task = asyncio.create_task(client.info(server_a.address))
        _, client_addr = await server_a.recv()
        players_task = asyncio.create_task(client.players(server_a.address))
        await server_a.recv()
        queued_task = asyncio.create_task(client.info(server_a.address))
        other_task = asyncio.create_task(client.info(server_b.address))
        _, other_client_addr = await server_b.recv()
        await asyncio.sleep(0.02)
        with pytest.raises(TimeoutError):
            await server_a.recv(0.05)

        server_a.send(b"\xff\xff\xff\xff\x00", client_addr)
        results = await asyncio.wait_for(
            asyncio.gather(info_task, players_task, return_exceptions=True),
            1.0,
        )
        assert all(isinstance(result, PayloadError) for result in results)
        assert results[0] is results[1]

        server_b.send(simple(source_info_payload(name="Other")), other_client_addr)
        other_event = await asyncio.wait_for(other_task, 1.0)
        assert isinstance(other_event, ClientEventInfo)
        assert other_event.name == "Other"

        _, queued_addr = await server_a.recv()
        server_a.send(simple(source_info_payload(name="Queued")), queued_addr)
        queued_event = await asyncio.wait_for(queued_task, 1.0)
        assert isinstance(queued_event, ClientEventInfo)
        assert queued_event.name == "Queued"
        await client.close()


async def test_malformed_datagram_is_atomic_and_later_requests_proceed() -> None:
    """Malformed parsing leaves protocol state unchanged for later requests."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()

        first = asyncio.create_task(client.info(server.address))
        _, client_addr = await server.recv()
        server.send(simple(challenge_payload(50)), client_addr)
        retry, _ = await server.recv()
        assert request_challenge(retry) == 50
        server.send(simple(source_info_payload(name="First")), client_addr)
        await asyncio.wait_for(first, 1.0)

        second = asyncio.create_task(client.info(server.address))
        request, _ = await server.recv()
        assert request_challenge(request) == 50
        malformed = simple(b"\x41" + struct.pack("<i", 999) + b"\x00")
        server.send(malformed, client_addr)
        with pytest.raises(PayloadError):
            await asyncio.wait_for(second, 0.5)

        third = asyncio.create_task(client.info(server.address))
        request3, client_addr3 = await server.recv()
        assert request_challenge(request3) == 50
        server.send(simple(source_info_payload(name="AfterError")), client_addr3)
        event3 = await asyncio.wait_for(third, 1.0)
        assert isinstance(event3, ClientEventInfo)
        assert event3.name == "AfterError"
        await client.close()


async def test_target_event_wins_over_same_wake_malformed_datagram() -> None:
    """A target event succeeds even if malformed data arrives before it resumes."""
    client, transport = await _connected_fake_client(remote=None)
    addr = ("127.0.0.1", 27015)
    try:
        task = asyncio.create_task(client.info(addr))
        await wait_until(lambda: len(transport.sent) == 1)
        client.datagram_received(simple(source_info_payload(name="Target")), addr)
        client.datagram_received(b"\xff\xff\xff\xff\x00", addr)

        event = await asyncio.wait_for(task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Target"
    finally:
        await client.close()


async def test_malformed_datagram_after_challenge_fails_active_request() -> None:
    """A malformed datagram after a challenge fails the active request."""
    client, transport = await _connected_fake_client(remote=None)
    addr = ("127.0.0.1", 27015)
    try:
        task = asyncio.create_task(client.info(addr))
        await wait_until(lambda: len(transport.sent) == 1)
        client.datagram_received(simple(challenge_payload(77)), addr)
        client.datagram_received(b"\xff\xff\xff\xff\x00", addr)
        with pytest.raises(PayloadError):
            await asyncio.wait_for(task, 1.0)

        next_task = asyncio.create_task(client.info(addr))
        await wait_until(lambda: len(transport.sent) == 2)
        assert request_challenge(transport.sent[-1][0]) == 77
        client.datagram_received(simple(source_info_payload(name="After")), addr)
        event = await asyncio.wait_for(next_task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "After"
    finally:
        await client.close()


async def test_malformed_datagram_ignored_while_idle() -> None:
    """A malformed datagram with no active request is ignored."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        first = asyncio.create_task(client.info(server.address))
        _, client_addr = await server.recv()
        server.send(simple(source_info_payload(name="First")), client_addr)
        await asyncio.wait_for(first, 1.0)

        server.send(b"\x00", client_addr)
        await asyncio.sleep(0.05)

        second = asyncio.create_task(client.info(server.address))
        request, client_addr = await server.recv()
        assert request_challenge(request) == -1
        server.send(simple(source_info_payload(name="Second")), client_addr)
        event = await asyncio.wait_for(second, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Second"
        await client.close()


async def test_cancel_releases_key_and_wakes_queued_request() -> None:
    """Canceling an active request releases its key and wakes the queued request."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        first_task = asyncio.create_task(client.info(server.address))
        await server.recv()
        second_task = asyncio.create_task(client.info(server.address))
        await asyncio.sleep(0.02)
        with pytest.raises(TimeoutError):
            await server.recv(0.05)

        first_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first_task

        _, client_addr = await server.recv()
        server.send(simple(source_info_payload(name="Queued")), client_addr)
        event = await asyncio.wait_for(second_task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "Queued"
        await client.close()


async def test_cancel_preserves_state_and_other_pending_challenge_processing() -> None:
    """Cancellation keeps protocol state and unrelated pending requests alive."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()

        first = asyncio.create_task(client.info(server.address))
        _, client_addr = await server.recv()
        server.send(simple(challenge_payload(321)), client_addr)
        retry, _ = await server.recv()
        assert request_challenge(retry) == 321
        server.send(simple(source_info_payload(name="First")), client_addr)
        await asyncio.wait_for(first, 1.0)

        info_task = asyncio.create_task(client.info(server.address))
        info_request, _ = await server.recv()
        assert request_challenge(info_request) == 321
        players_task = asyncio.create_task(client.players(server.address))
        players_request, _ = await server.recv()
        assert request_selector(players_request) == 0x55
        assert request_challenge(players_request) == 321

        info_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await info_task

        server.send(simple(challenge_payload(888)), client_addr)
        retry_players, retry_addr = await server.recv()
        assert request_selector(retry_players) == 0x55
        assert request_challenge(retry_players) == 888
        server.send(simple(players_payload([(0, "P", 1, 2.0)])), retry_addr)
        players_event = await asyncio.wait_for(players_task, 1.0)
        assert isinstance(players_event, ClientEventPlayers)

        rules_task = asyncio.create_task(client.rules(server.address))
        rules_request, rules_addr = await server.recv()
        assert request_challenge(rules_request) == 888
        server.send(simple(rules_payload([(b"a", b"b")])), rules_addr)
        rules_event = await asyncio.wait_for(rules_task, 1.0)
        assert isinstance(rules_event, ClientEventRules)
        await client.close()


async def test_canceled_request_does_not_retry_on_later_challenge() -> None:
    """A canceled request sends no further retries when a challenge arrives."""
    async with udp_server() as server:
        client = AsyncA2S.from_ipv4()
        await client.start()
        task = asyncio.create_task(client.info(server.address))
        _, client_addr = await server.recv()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        server.send(simple(challenge_payload(555)), client_addr)
        await asyncio.sleep(0.1)
        with pytest.raises(TimeoutError):
            await server.recv(0.1)

        next_task = asyncio.create_task(client.info(server.address))
        request, client_addr = await server.recv()
        assert request_challenge(request) == 555
        server.send(simple(source_info_payload(name="AfterCancel")), client_addr)
        event = await asyncio.wait_for(next_task, 1.0)
        assert isinstance(event, ClientEventInfo)
        assert event.name == "AfterCancel"
        await client.close()


async def test_connection_lost_none_notifies_active_and_queued_requests() -> None:
    """connection_lost(None) clears transport and fails pending requests cleanly."""
    client, transport = await _connected_fake_client()
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    queued = asyncio.create_task(client.info())
    await asyncio.sleep(0.02)
    client.connection_lost(None)
    transport.on_close = None
    for task in (active, queued):
        with pytest.raises(ConnectionError):
            await asyncio.wait_for(task, 1.0)
    with pytest.raises(RuntimeError):
        _ = client.transport
    assert await asyncio.wait_for(client.close(), 1.0) is None
    assert await client.close() is None


async def test_connection_lost_exception_delivered_to_first_close() -> None:
    """connection_lost(exc) clears transport and delivers exc to the first close."""
    client, transport = await _connected_fake_client()
    loss = ConnectionResetError("reset")
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    queued = asyncio.create_task(client.info())
    await asyncio.sleep(0.02)
    client.connection_lost(loss)
    transport.on_close = None
    for task in (active, queued):
        with pytest.raises(ConnectionResetError) as excinfo:
            await asyncio.wait_for(task, 1.0)
        assert excinfo.value is loss
    with pytest.raises(RuntimeError):
        _ = client.transport
    with pytest.raises(ConnectionResetError) as excinfo:
        await asyncio.wait_for(client.close(), 1.0)
    assert excinfo.value is loss
    assert await client.close() is None


async def test_connection_lost_before_start_and_after_retire_is_noop() -> None:
    """connection_lost before start or after retirement has no effect."""
    transport = FakeDatagramTransport()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        target.connection_made(transport)

    client = AsyncA2S(connector)
    client.connection_lost(None)
    transport.on_close = lambda: client.connection_lost(None)
    await client.start()
    await client.close()
    client.connection_lost(ConnectionResetError("late"))
    assert await client.close() is None


async def test_transport_property_from_different_loop_raises_runtime_error() -> None:
    """The transport property enforces event loop affinity."""
    client, _ = await _connected_fake_client()

    def access_in_other_loop() -> object:
        other_loop = asyncio.new_event_loop()

        async def access() -> object:
            return client.transport

        try:
            return other_loop.run_until_complete(access())
        finally:
            other_loop.close()

    with pytest.raises(RuntimeError):
        await asyncio.to_thread(access_in_other_loop)
    await client.close()


async def test_datagram_callback_from_different_loop_is_ignored() -> None:
    """Datagram callbacks invoked from another running loop are ignored."""
    client, transport = await _connected_fake_client()
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    packet = simple(source_info_payload(name="Foreign"))
    addr = ("127.0.0.1", 27015)

    def deliver_in_other_loop() -> None:
        other_loop = asyncio.new_event_loop()

        async def deliver() -> None:
            client.connection_made(FakeDatagramTransport())
            client.connection_lost(ConnectionResetError("foreign"))
            client.datagram_received(packet, addr)

        try:
            other_loop.run_until_complete(deliver())
        finally:
            other_loop.close()

    await asyncio.to_thread(deliver_in_other_loop)
    await asyncio.sleep(0.02)
    assert not active.done()

    client.datagram_received(simple(source_info_payload(name="Local")), addr)
    event = await asyncio.wait_for(active, 1.0)
    assert isinstance(event, ClientEventInfo)
    assert event.name == "Local"
    await client.close()


async def test_failed_start_rolls_back_loop_binding() -> None:
    """A failed start restores an unbound unstarted client."""
    transport = FakeDatagramTransport()
    attempts = 0
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ValueError("failed")
        target.connection_made(transport)

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)

    def start_on_other_loop() -> None:
        other_loop = asyncio.new_event_loop()
        try:
            with pytest.raises(ValueError, match="failed"):
                other_loop.run_until_complete(client.start())
        finally:
            other_loop.close()

    await asyncio.to_thread(start_on_other_loop)
    await client.start()
    assert attempts == 2
    assert client.transport is transport
    await client.close()


async def test_close_during_start_waits_for_start_to_settle() -> None:
    """close() during start waits, then closes the client if start succeeds."""
    transport = FakeDatagramTransport()
    entered = asyncio.Event()
    release = asyncio.Event()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        target.connection_made(transport)
        entered.set()
        await release.wait()

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    start_task = asyncio.create_task(client.start())
    await asyncio.wait_for(entered.wait(), 1.0)
    close_task = asyncio.create_task(client.close())
    await asyncio.sleep(0.02)
    assert not close_task.done()
    assert not transport.closed

    release.set()
    await asyncio.wait_for(start_task, 1.0)
    assert await asyncio.wait_for(close_task, 1.0) is None
    assert transport.closed


async def test_close_during_failed_start_returns_none() -> None:
    """close() during a failing start waits and then returns None."""
    entered = asyncio.Event()
    release = asyncio.Event()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        entered.set()
        await release.wait()
        raise ValueError("failed")

    client = AsyncA2S(connector)
    start_task = asyncio.create_task(client.start())
    await asyncio.wait_for(entered.wait(), 1.0)
    close_task = asyncio.create_task(client.close())
    await asyncio.sleep(0.02)
    assert not close_task.done()

    release.set()
    with pytest.raises(ValueError, match="failed"):
        await asyncio.wait_for(start_task, 1.0)
    assert await asyncio.wait_for(close_task, 1.0) is None
    with pytest.raises(RuntimeError):
        _ = client.transport


async def test_explicit_close_retires_client_and_forbids_restart() -> None:
    """Explicit close retires the client for future operations."""
    client, transport = await _connected_fake_client()
    await client.close()
    assert transport.closed
    with pytest.raises(RuntimeError):
        await client.start()
    for method_name in ("info", "players", "rules"):
        method = getattr(client, method_name)
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(method(), 0.2)
    assert await client.close() is None


async def test_start_and_requests_while_starting_raise_runtime_error() -> None:
    """Operations during an in-flight start are rejected."""
    transport = FakeDatagramTransport()
    entered = asyncio.Event()
    release = asyncio.Event()
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> None:
        target.connection_made(transport)
        entered.set()
        await release.wait()

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    start_task = asyncio.create_task(client.start())
    await asyncio.wait_for(entered.wait(), 1.0)
    with pytest.raises(RuntimeError):
        await client.start()
    for method_name in ("info", "players", "rules"):
        method = getattr(client, method_name)
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(method(("127.0.0.1", 27015)), 0.2)

    release.set()
    await asyncio.wait_for(start_task, 1.0)
    await client.close()


async def test_same_key_requests_are_granted_in_fifo_order() -> None:
    """Queued same-key requests are served in FIFO order."""
    client, transport = await _connected_fake_client()
    addr = ("127.0.0.1", 27015)
    try:
        first = asyncio.create_task(client.info())
        await wait_until(lambda: len(transport.sent) == 1)
        second = asyncio.create_task(client.info())
        third = asyncio.create_task(client.info())
        await asyncio.sleep(0.02)
        assert len(transport.sent) == 1

        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        await wait_until(lambda: len(transport.sent) == 2)
        assert not second.done()
        assert not third.done()

        client.datagram_received(simple(source_info_payload(name="Second")), addr)
        event2 = await asyncio.wait_for(second, 1.0)
        assert isinstance(event2, ClientEventInfo)
        assert event2.name == "Second"

        await wait_until(lambda: len(transport.sent) == 3)
        assert not third.done()
        client.datagram_received(simple(source_info_payload(name="Third")), addr)
        event3 = await asyncio.wait_for(third, 1.0)
        assert isinstance(event3, ClientEventInfo)
        assert event3.name == "Third"
    finally:
        await client.close()


async def test_canceling_queued_request_leaves_active_and_fifo_order() -> None:
    """Canceling a queued request removes it without disturbing the queue."""
    client, transport = await _connected_fake_client()
    addr = ("127.0.0.1", 27015)
    try:
        first = asyncio.create_task(client.info())
        await wait_until(lambda: len(transport.sent) == 1)
        canceled = asyncio.create_task(client.info())
        third = asyncio.create_task(client.info())
        await asyncio.sleep(0.02)
        canceled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await canceled
        assert len(transport.sent) == 1

        client.datagram_received(simple(source_info_payload(name="First")), addr)
        first_event = await asyncio.wait_for(first, 1.0)
        assert isinstance(first_event, ClientEventInfo)
        assert first_event.name == "First"

        await wait_until(lambda: len(transport.sent) == 2)
        assert not third.done()
        client.datagram_received(simple(source_info_payload(name="Third")), addr)
        third_event = await asyncio.wait_for(third, 1.0)
        assert isinstance(third_event, ClientEventInfo)
        assert third_event.name == "Third"
    finally:
        await client.close()


async def test_canceling_queued_request_after_next_slot_granted_preserves_fifo() -> None:
    """Canceling a queued request after the next slot is granted keeps FIFO order."""
    client, transport = await _connected_fake_client()
    addr = ("127.0.0.1", 27015)
    try:
        first = asyncio.create_task(client.info())
        await wait_until(lambda: len(transport.sent) == 1)
        second = asyncio.create_task(client.info())
        third = asyncio.create_task(client.info())
        await asyncio.sleep(0.02)

        client.datagram_received(simple(source_info_payload(name="First")), addr)
        third.cancel()
        first_event = await asyncio.wait_for(first, 1.0)
        assert isinstance(first_event, ClientEventInfo)
        assert first_event.name == "First"
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(third, 1.0)

        await wait_until(lambda: len(transport.sent) == 2)
        assert not second.done()
        client.datagram_received(simple(source_info_payload(name="Second")), addr)
        second_event = await asyncio.wait_for(second, 1.0)
        assert isinstance(second_event, ClientEventInfo)
        assert second_event.name == "Second"
    finally:
        await client.close()


async def test_concurrent_close_waits_for_same_teardown_and_reports_loss_once() -> None:
    """Concurrent close calls wait for one teardown and only first sees loss."""
    client, transport = await _connected_fake_client()
    transport.on_close = None
    loss = ConnectionResetError("lost")
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    close1 = asyncio.create_task(client.close())
    close2 = asyncio.create_task(client.close())
    await asyncio.sleep(0.02)
    assert not close1.done()
    assert not close2.done()
    assert transport.close_count == 1

    client.connection_lost(loss)
    with pytest.raises(ConnectionResetError) as excinfo:
        await asyncio.wait_for(close1, 1.0)
    assert excinfo.value is loss
    assert await asyncio.wait_for(close2, 1.0) is None
    with pytest.raises(ConnectionResetError) as active_exc:
        await asyncio.wait_for(active, 1.0)
    assert active_exc.value is loss
    assert await client.close() is None


async def test_datagrams_ignored_while_closing() -> None:
    """Datagrams arriving during teardown do not complete pending requests."""
    client, transport = await _connected_fake_client()
    transport.on_close = None
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    close_task = asyncio.create_task(client.close())
    await wait_until(lambda: transport.closed)
    client.datagram_received(
        simple(source_info_payload(name="Late")),
        ("127.0.0.1", 27015),
    )
    await asyncio.sleep(0.02)
    assert not active.done()
    assert not close_task.done()

    client.connection_lost(None)
    with pytest.raises(ConnectionError):
        await asyncio.wait_for(active, 1.0)
    assert await asyncio.wait_for(close_task, 1.0) is None


async def test_synchronous_transport_close_exception_retires_and_fails_pending() -> None:
    """A synchronous transport.close() failure retires client and fails pending."""
    loss = ConnectionResetError("close failed")
    transport = _FailingCloseTransport(loss)
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address:
        target.connection_made(transport)
        return ("127.0.0.1", 27015)

    client = AsyncA2S(connector)
    await client.start()
    active = asyncio.create_task(client.info())
    await wait_until(lambda: len(transport.sent) == 1)
    with pytest.raises(ConnectionResetError) as excinfo:
        await asyncio.wait_for(client.close(), 1.0)
    assert excinfo.value is loss
    with pytest.raises(ConnectionResetError) as pending_info:
        await asyncio.wait_for(active, 1.0)
    assert pending_info.value is loss
    with pytest.raises(RuntimeError):
        _ = client.transport
    assert await client.close() is None
    with pytest.raises(RuntimeError):
        await client.start()


async def test_second_connection_made_raises_runtime_error() -> None:
    """A second connection_made call is rejected without replacing transport."""
    client, transport = await _connected_fake_client()
    other = FakeDatagramTransport()
    with pytest.raises(RuntimeError):
        client.connection_made(other)
    assert client.transport is transport
    await client.close()


async def test_send_failure_is_raised_from_request() -> None:
    """A transport send failure is raised from the pending request."""
    loss = OSError("send failed")
    transport = _FailingSendTransport(loss)
    client: AsyncA2S

    async def connector(target: AsyncA2S) -> Address:
        target.connection_made(transport)
        return ("127.0.0.1", 27015)

    client = AsyncA2S(connector)
    transport.on_close = lambda: client.connection_lost(None)
    await client.start()
    with pytest.raises(OSError) as excinfo:  # noqa: PT011
        await asyncio.wait_for(client.info(), 1.0)
    assert excinfo.value is loss
    await client.close()


async def test_custom_protocol_factory_is_used_by_constructors() -> None:
    """A custom protocol factory overrides the default through constructors."""

    class CustomProtocol:
        def __init__(self) -> None:
            self.delegate = A2SClientProtocol()
            self.calls: list[object] = []

        def receive_datagram(self, data: bytes) -> None:
            self.delegate.receive_datagram(data)

        def events_received(self) -> list[ClientEvent]:
            return self.delegate.events_received()

        def info(self) -> ClientPacketInfo:
            self.calls.append("info")
            return self.delegate.info()

        def players(self) -> ClientPacketPlayers:
            self.calls.append("players")
            return self.delegate.players()

        def rules(self) -> ClientPacketRules:
            self.calls.append("rules")
            return self.delegate.rules()

    created: list[CustomProtocol] = []

    def factory() -> CustomProtocol:
        protocol = CustomProtocol()
        created.append(protocol)
        return protocol

    def handler(server: UdpServer, data: bytes, addr: Address) -> None:
        server.send(simple(source_info_payload(name="Custom")), addr)

    async with udp_server(handler) as server:
        client = AsyncA2S.from_addr(
            "127.0.0.1",
            server.port,
            protocol_factory=factory,
        )
        async with client:
            event = await asyncio.wait_for(client.info(), 1.0)

    assert isinstance(event, ClientEventInfo)
    assert len(created) == 1
    assert created[0].calls == ["info"]
