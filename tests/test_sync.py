"""Conformance tests for the synchronous A2S clients."""

from __future__ import annotations

import errno
import inspect
import socket

import pytest

from little_a2s import (
    A2S,
    A2SClientProtocol,
    A2SGoldsource,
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

from ._sync_helpers import (
    Handler,
    UDPServer,
    challenge_datagram,
    goldsource_info_payload,
    make_client_socket,
    malformed_challenge_datagram,
    packet_challenge,
    players_payload,
    rules_payload,
    simple_datagram,
    source_info_payload,
    source_multipart,
)


def _respond_info(server: UDPServer, data: bytes, peer: tuple) -> None:
    assert data is not None
    server.send(simple_datagram(source_info_payload(name="source")), peer)


def _respond_named_info(name: str) -> Handler:
    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server.send(simple_datagram(source_info_payload(name=name)), peer)

    return handler


def test_client_uses_udp_datagram_socket() -> None:
    """Clients use UDP datagram sockets for request/response traffic."""
    with UDPServer(_respond_info) as server:
        sock = make_client_socket()
        with A2S(sock) as client:
            event = client.info(server.address)

        assert isinstance(event, ClientEventInfo)
        assert event.name == "source"
        assert len(server.requests) == 1


@pytest.mark.parametrize(
    ("client_cls", "method_name", "expected_request", "response_payload", "event_cls"),
    [
        (
            A2S,
            "info",
            b"\xff\xff\xff\xffTSource Engine Query\x00\xff\xff\xff\xff",
            source_info_payload(name="source"),
            ClientEventInfo,
        ),
        (
            A2SGoldsource,
            "info",
            b"\xff\xff\xff\xffTSource Engine Query\x00\xff\xff\xff\xff",
            goldsource_info_payload(name="goldsource"),
            ClientEventGoldsourceInfo,
        ),
        (
            A2S,
            "players",
            b"\xff\xff\xff\xffU\xff\xff\xff\xff",
            players_payload(name="alice"),
            ClientEventPlayers,
        ),
        (
            A2SGoldsource,
            "players",
            b"\xff\xff\xff\xffU\xff\xff\xff\xff",
            players_payload(name="goldsource-player"),
            ClientEventPlayers,
        ),
        (
            A2S,
            "rules",
            b"\xff\xff\xff\xffV\xff\xff\xff\xff",
            rules_payload(((b"source-rule", b"1"),)),
            ClientEventRules,
        ),
        (
            A2SGoldsource,
            "rules",
            b"\xff\xff\xff\xffV\xff\xff\xff\xff",
            rules_payload(((b"goldsource-rule", b"1"),)),
            ClientEventRules,
        ),
    ],
)
def test_request_methods_send_packets_and_return_events(
    client_cls: type[A2S | A2SGoldsource],
    method_name: str,
    expected_request: bytes,
    response_payload: bytes,
    event_cls: type[object],
) -> None:
    """Request methods accept positional addr and send corresponding packets."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server.send(simple_datagram(response_payload), peer)

    with UDPServer(handler) as server:
        with client_cls.from_ipv4(timeout=0.5) as client:
            event = getattr(client, method_name)(server.address)

        assert isinstance(event, event_cls)
        assert server.requests == [expected_request]


@pytest.mark.parametrize("client_cls", [A2S, A2SGoldsource])
def test_constructor_rejects_non_datagram_socket(
    client_cls: type[A2S | A2SGoldsource],
) -> None:
    """Constructors require a socket whose type is SOCK_DGRAM."""
    stream_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(TypeError):
            client_cls(stream_socket)
    finally:
        stream_socket.close()


@pytest.mark.parametrize("client_cls", [A2S, A2SGoldsource])
def test_context_manager_owns_socket_and_has_no_close_method(
    client_cls: type[A2S | A2SGoldsource],
) -> None:
    """The client owns and closes the supplied socket; there is no close()."""
    sock = make_client_socket()
    client = client_cls(sock)

    assert not hasattr(client, "close")

    with client as entered:
        assert entered is client

    assert sock.fileno() == -1


def test_connected_socket_inferred_from_getpeername_and_forbids_addr() -> None:
    """A connected socket provides the default address and forbids addr=."""
    with UDPServer(_respond_info) as server:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(server.address)
        with A2S(sock) as client:
            event = client.info()
            assert isinstance(event, ClientEventInfo)
            assert event.name == "source"

            with pytest.raises(TypeError):
                client.info(server.address)


def test_unconnected_socket_requires_explicit_addr() -> None:
    """An unconnected socket requires an explicit request address."""
    with A2S.from_ipv4(timeout=0.5) as client:
        with pytest.raises(TypeError):
            client.info()
        with pytest.raises(TypeError):
            client.players()
        with pytest.raises(TypeError):
            client.rules()


def test_other_getpeername_error_propagates_from_construction() -> None:
    """Non-ENOTCONN errors from getpeername propagate from construction."""

    class FailingPeerSocket(socket.socket):
        def getpeername(self) -> tuple:
            raise OSError(errno.EINVAL, "getpeername failed")

    sock = FailingPeerSocket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(OSError) as exc_info:  # noqa: PT011
            A2S(sock)
        assert exc_info.value.errno == errno.EINVAL
    finally:
        sock.close()


def test_from_addr_raises_oserror_when_resolution_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """from_addr raises OSError when resolution returns no addresses."""

    def fake_getaddrinfo(*args: object, **kwargs: object) -> list[tuple]:
        assert args or kwargs
        return []

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(OSError):  # noqa: PT011
        A2S.from_addr("unresolvable.invalid", 27015, timeout=0.5)


@pytest.mark.parametrize(
    ("prefer_ipv4", "expected_name"),
    [(True, "ipv4"), (False, "ipv6")],
)
def test_from_addr_v4_preference_and_udp_resolution(
    monkeypatch: pytest.MonkeyPatch,
    prefer_ipv4: bool,  # noqa: FBT001
    expected_name: str,
) -> None:
    """from_addr resolves for UDP and selects IPv4 first only when preferred."""
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    with (
        UDPServer(_respond_named_info("ipv4")) as v4_server,
        UDPServer(_respond_named_info("ipv6"), family=socket.AF_INET6) as v6_server,
    ):

        def fake_getaddrinfo(*args: object, **kwargs: object) -> list[tuple]:
            calls.append((args, kwargs))
            return [
                (
                    socket.AF_INET6,
                    socket.SOCK_DGRAM,
                    socket.IPPROTO_UDP,
                    "",
                    v6_server.raw_address,
                ),
                (
                    socket.AF_INET,
                    socket.SOCK_DGRAM,
                    socket.IPPROTO_UDP,
                    "",
                    v4_server.address,
                ),
            ]

        monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

        with A2S.from_addr(
            "example.invalid",
            27015,
            timeout=0.5,
            prefer_ipv4=prefer_ipv4,
        ) as client:
            event = client.info()

        assert event.name == expected_name
        assert len(calls) == 1
        call_args, call_kwargs = calls[0]
        requested_type = call_kwargs.get("type")
        if requested_type is None and len(call_args) >= 3:
            requested_type = call_args[2]
        assert requested_type == socket.SOCK_DGRAM


def test_from_addr_timeout_semantics_and_default() -> None:
    """from_addr passes timeout directly to socket.settimeout with default 3.0."""
    assert inspect.signature(A2S.from_addr).parameters["timeout"].default == 3.0

    with UDPServer() as server:
        with pytest.raises(TypeError):
            A2S.from_addr("127.0.0.1", server.address[1], timeout="invalid")  # ty: ignore[invalid-argument-type]
        with pytest.raises(ValueError):  # noqa: PT011
            A2S.from_addr("127.0.0.1", server.address[1], timeout=-1)

        # These are accepted by socket.settimeout and must construct cleanly.
        with A2S.from_addr("127.0.0.1", server.address[1], timeout=None):
            pass
        with A2S.from_addr("127.0.0.1", server.address[1], timeout=0):
            pass


def test_from_ipv4_and_ipv6_create_family_specific_unconnected_sockets() -> None:
    """from_ipv4/from_ipv6 create unconnected UDP sockets for their family."""
    with (
        UDPServer(_respond_info) as v4_server,
        UDPServer(_respond_named_info("v6"), family=socket.AF_INET6) as v6_server,
    ):
        with A2S.from_ipv4(timeout=0.5) as client4:
            event4 = client4.info(v4_server.address)
            assert isinstance(event4, ClientEventInfo)

        with A2S.from_ipv6(timeout=0.5) as client6:
            event6 = client6.info(v6_server.raw_address)
            assert isinstance(event6, ClientEventInfo)


def test_family_constructors_default_timeout_and_settimeout_semantics() -> None:
    """from_ipv4/from_ipv6 use timeout=3.0 and pass timeout directly to socket."""
    assert inspect.signature(A2S.from_ipv4).parameters["timeout"].default == 3.0
    assert inspect.signature(A2S.from_ipv6).parameters["timeout"].default == 3.0

    for factory in (A2S.from_ipv4, A2S.from_ipv6):
        with pytest.raises(TypeError):
            factory(timeout="invalid")  # ty: ignore[invalid-argument-type]
        with pytest.raises(ValueError):  # noqa: PT011
            factory(timeout=-1)
        with factory(timeout=None):
            pass
        with factory(timeout=0):
            pass


def test_unconnected_rejects_hostname_before_sending() -> None:
    """Unconnected clients reject hostnames rather than resolving them."""
    with UDPServer() as server:
        with A2S.from_ipv4(timeout=0.1) as client, pytest.raises((TypeError, ValueError)):
            client.info(("localhost", server.address[1]))

        assert not server.wait_for_requests(1, timeout=0.2)


def test_unconnected_rejects_invalid_address_forms() -> None:
    """Invalid address forms raise TypeError or ValueError before sending."""
    with UDPServer() as server:
        port = server.address[1]
        invalid_addresses = [
            "127.0.0.1:27015",
            (),
            ("127.0.0.1",),
            (123, port),
            ("127.0.0.1", "not-a-port"),
            ("127.0.0.1", 65536),
            ("127.0.0.1", port, 0),
            ("127.0.0.1", port, 0, 0),
            ("::1", port, "not-an-int", 0),
            ("::1", port, 0, "not-an-int"),
            ("::1", port, -1, 0),
            ("::1", port, 0, 0x100000000),
        ]
        with A2S.from_ipv4(timeout=0.05) as client:
            for addr in invalid_addresses:
                with pytest.raises((TypeError, ValueError)):
                    client.info(addr)  # ty: ignore[no-matching-overload]


def test_unconnected_accepts_ipv4_and_ipv6_address_forms() -> None:
    """Unconnected clients accept numeric IPv4 and IPv6 address forms."""
    with (
        UDPServer(_respond_info) as v4_server,
        UDPServer(_respond_named_info("v6"), family=socket.AF_INET6) as v6_server,
    ):
        with A2S.from_ipv4(timeout=0.5) as client4:
            event4 = client4.info(v4_server.address)
            assert isinstance(event4, ClientEventInfo)

        with A2S.from_ipv6(timeout=0.5) as client6:
            event6 = client6.info(v6_server.raw_address)
            assert isinstance(event6, ClientEventInfo)
            event6_short = client6.info(v6_server.address)
            assert isinstance(event6_short, ClientEventInfo)


def test_ipv6_address_identity_ignores_flowinfo_and_scopeid() -> None:
    """IPv6 flow-info/scope-id aliases share canonical host+port identity."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        request_number = len(server.requests)
        if request_number == 1:
            server.send(challenge_datagram(777), peer)
        elif request_number == 2:
            server.send(simple_datagram(source_info_payload(name="v6")), peer)
        elif request_number == 3:
            server.send(simple_datagram(players_payload()), peer)

    with UDPServer(handler, family=socket.AF_INET6) as server:
        with A2S.from_ipv6(timeout=0.5) as client:
            info = client.info(("::1", server.address[1], 0, 0))
            assert info.name == "v6"

            players = client.players(("::1", server.address[1]))
            assert isinstance(players, ClientEventPlayers)

        assert [packet_challenge(request) for request in server.requests] == [-1, 777, 777]


def test_socket_timeout_raises_timeout_error() -> None:
    """A socket timeout while waiting raises TimeoutError."""
    with (
        UDPServer() as server,
        A2S.from_ipv4(timeout=0.05) as client,
        pytest.raises(TimeoutError),
    ):
        client.info(server.address)


def test_malformed_datagram_from_request_address_raises_payload_error() -> None:
    """Malformed datagrams from the requested address raise PayloadError."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server.send(simple_datagram(b"\x99"), peer)

    with (
        UDPServer(handler) as server,
        A2S.from_ipv4(timeout=0.5) as client,
        pytest.raises(PayloadError),
    ):
        client.info(server.address)


def test_unrelated_event_from_request_address_is_ignored_while_waiting() -> None:
    """Non-target, non-challenge events are ignored and waiting continues."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server.send(simple_datagram(players_payload()), peer)
        server.send(simple_datagram(source_info_payload(name="after-unrelated")), peer)

    with UDPServer(handler) as server:
        sock = make_client_socket()
        with A2S(sock) as client:
            event = client.info(server.address)

        assert event.name == "after-unrelated"
        assert len(server.requests) == 1


def test_unknown_source_datagram_is_dropped_before_protocol_lookup() -> None:
    """Datagrams from an unknown source are dropped without affecting a request."""
    intruder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    intruder.bind(("127.0.0.1", 0))
    try:

        def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
            assert data is not None
            intruder.sendto(simple_datagram(b"\x99"), peer)
            server.send(simple_datagram(source_info_payload(name="from-requested")), peer)

        with UDPServer(handler) as server:
            sock = make_client_socket()
            with A2S(sock) as client:
                event = client.info(server.address)

            assert event.name == "from-requested"
    finally:
        intruder.close()


def test_known_nonrequest_source_datagram_is_dropped_before_protocol_lookup() -> None:
    """Malformed background traffic from a known non-request address is dropped."""

    def handler_b(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server.send(simple_datagram(source_info_payload(name="b")), peer)

    server_b = UDPServer(handler_b)

    def handler_a(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server_b.send(simple_datagram(b"\x99"), peer)
        server.send(simple_datagram(source_info_payload(name="a")), peer)

    with server_b, UDPServer(handler_a) as server_a:
        sock = make_client_socket()
        with A2S(sock) as client:
            first = client.info(server_b.address)
            assert first.name == "b"

            second = client.info(server_a.address)
            assert second.name == "a"


def test_send_failure_propagates_oserror() -> None:
    """Socket send failures propagate as OSError."""
    sock = make_client_socket()
    client = A2S(sock)
    sock.close()

    with UDPServer() as server:
        with pytest.raises(OSError) as exc_info:  # noqa: PT011
            client.info(server.address)
        assert not isinstance(exc_info.value, TimeoutError)


def test_receive_failure_propagates_oserror() -> None:
    """Socket receive failures propagate as OSError."""
    placeholder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    placeholder.bind(("127.0.0.1", 0))
    unused_port = placeholder.getsockname()[1]
    placeholder.close()

    with A2S.from_addr("127.0.0.1", unused_port, timeout=0.5) as client:
        with pytest.raises(OSError) as exc_info:  # noqa: PT011
            client.info()
        assert not isinstance(exc_info.value, TimeoutError)


def test_challenge_persists_for_later_requests_to_same_address() -> None:
    """A successful challenge persists in later requests to the same address."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        request_number = len(server.requests)
        if request_number == 1:
            server.send(challenge_datagram(111), peer)
        elif request_number == 2:
            server.send(simple_datagram(source_info_payload(name="challenged")), peer)
        elif request_number == 3:
            server.send(simple_datagram(players_payload()), peer)

    with UDPServer(handler) as server:
        with A2S.from_ipv4(timeout=0.5) as client:
            info = client.info(server.address)
            assert info.name == "challenged"

            players = client.players(server.address)
            assert isinstance(players, ClientEventPlayers)

        assert [packet_challenge(request) for request in server.requests] == [-1, 111, 111]


def test_all_challenges_raise_challenge_error_after_three_sends() -> None:
    """A request sends at most three times and then raises ChallengeError."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        del data
        new_challenge = 100 + len(server.requests)
        server.send(challenge_datagram(new_challenge), peer)

    with UDPServer(handler) as server:
        with A2S.from_ipv4(timeout=0.5) as client, pytest.raises(ChallengeError):
            client.info(server.address)

        assert len(server.requests) == 3
        assert [packet_challenge(request) for request in server.requests] == [-1, 101, 102]


def test_target_event_after_two_challenges_succeeds_on_third_send() -> None:
    """A request can succeed on its third send after two challenges."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        del data
        request_number = len(server.requests)
        if request_number == 1:
            server.send(challenge_datagram(201), peer)
        elif request_number == 2:
            server.send(challenge_datagram(202), peer)
        elif request_number == 3:
            server.send(simple_datagram(source_info_payload(name="third")), peer)

    with UDPServer(handler) as server:
        with A2S.from_ipv4(timeout=0.5) as client:
            event = client.info(server.address)

        assert event.name == "third"
        assert len(server.requests) == 3
        assert [packet_challenge(request) for request in server.requests] == [-1, 201, 202]


def test_target_event_returns_immediately_processing_one_datagram() -> None:
    """The client processes one datagram at a time and returns a target immediately."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server.send(simple_datagram(source_info_payload(name="first")), peer)
        server.send(simple_datagram(b"\x99"), peer)

    with UDPServer(handler) as server:
        with A2S.from_ipv4(timeout=0.5) as client:
            event = client.info(server.address)

        assert event.name == "first"


def test_malformed_datagram_is_atomic_and_subsequent_requests_proceed() -> None:
    """Malformed datagrams raise PayloadError without corrupting protocol state."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        selector = data[4] if len(data) > 4 else None
        if selector == 0x54:
            info_requests = sum(
                1 for request in server.requests if len(request) > 4 and request[4] == 0x54
            )
            if info_requests == 1:
                server.send(challenge_datagram(301), peer)
            else:
                server.send(simple_datagram(source_info_payload(name="initial")), peer)
        elif selector == 0x55:
            server.send(malformed_challenge_datagram(999), peer)
        elif selector == 0x56:
            server.send(simple_datagram(rules_payload(((b"k", b"v"),))), peer)

    with UDPServer(handler) as server:
        with A2S.from_ipv4(timeout=0.5) as client:
            initial = client.info(server.address)
            assert initial.name == "initial"

            with pytest.raises(PayloadError):
                client.players(server.address)

            rules = client.rules(server.address)
            assert isinstance(rules, ClientEventRules)
            assert dict(rules.rules) == {b"k": b"v"}

        assert packet_challenge(server.requests[-1]) == 301


def test_context_manager_supports_sequential_requests_and_closes_socket() -> None:
    """Context managers return the client, allow sequential requests, and close."""

    def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
        selector = data[4] if len(data) > 4 else None
        if selector == 0x54:
            server.send(simple_datagram(source_info_payload(name="info")), peer)
        elif selector == 0x55:
            server.send(simple_datagram(players_payload()), peer)
        elif selector == 0x56:
            server.send(simple_datagram(rules_payload()), peer)

    with UDPServer(handler) as server:
        sock = make_client_socket()
        client = A2S(sock)
        with client as entered:
            assert entered is client
            info = client.info(server.address)
            players = client.players(server.address)
            rules = client.rules(server.address)
            assert isinstance(info, ClientEventInfo)
            assert isinstance(players, ClientEventPlayers)
            assert isinstance(rules, ClientEventRules)

        assert sock.fileno() == -1
        with pytest.raises(OSError):  # noqa: PT011
            client.info(server.address)


def test_context_manager_does_not_suppress_body_exceptions_and_closes_socket() -> None:
    """Exiting the context manager closes the socket without suppressing errors."""
    sock = make_client_socket()
    with pytest.raises(RuntimeError), A2S(sock):
        raise RuntimeError("body failure")

    assert sock.fileno() == -1


def test_protocol_challenge_state_is_isolated_per_address() -> None:
    """One unconnected client keeps independent challenges per address."""

    def make_handler(challenge_value: int, name: str) -> Handler:
        def handler(server: UDPServer, data: bytes, peer: tuple) -> None:
            selector = data[4] if len(data) > 4 else None
            request_number = len(server.requests)
            if selector == 0x54 and request_number == 1:
                server.send(challenge_datagram(challenge_value), peer)
            elif selector == 0x54:
                server.send(simple_datagram(source_info_payload(name=name)), peer)
            elif selector == 0x55:
                server.send(simple_datagram(players_payload()), peer)
            elif selector == 0x56:
                server.send(simple_datagram(rules_payload()), peer)

        return handler

    with (
        UDPServer(make_handler(111, "a")) as server_a,
        UDPServer(make_handler(222, "b")) as server_b,
    ):
        with A2S.from_ipv4(timeout=0.5) as client:
            assert client.info(server_a.address).name == "a"
            assert client.info(server_b.address).name == "b"
            assert isinstance(client.players(server_a.address), ClientEventPlayers)
            assert isinstance(client.players(server_b.address), ClientEventPlayers)

        assert [packet_challenge(r) for r in server_a.requests] == [-1, 111, 111]
        assert [packet_challenge(r) for r in server_b.requests] == [-1, 222, 222]


def test_background_challenge_does_not_mutate_another_address_state() -> None:
    """Background traffic from another known address never mutates its state."""

    def handler_b(server: UDPServer, data: bytes, peer: tuple) -> None:
        selector = data[4] if len(data) > 4 else None
        request_number = len(server.requests)
        if selector == 0x54 and request_number == 1:
            server.send(challenge_datagram(222), peer)
        elif selector == 0x54:
            server.send(simple_datagram(source_info_payload(name="b")), peer)
        elif selector == 0x55:
            server.send(simple_datagram(players_payload()), peer)

    server_b = UDPServer(handler_b)

    def handler_a(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server_b.send(challenge_datagram(999), peer)
        server.send(simple_datagram(source_info_payload(name="a")), peer)

    with server_b, UDPServer(handler_a) as server_a:
        with A2S.from_ipv4(timeout=0.5) as client:
            info_b = client.info(server_b.address)
            assert info_b.name == "b"

            info_a = client.info(server_a.address)
            assert info_a.name == "a"

            players_b = client.players(server_b.address)
            assert isinstance(players_b, ClientEventPlayers)

        assert [packet_challenge(r) for r in server_b.requests] == [-1, 222, 222]


def test_multipart_state_is_isolated_per_address_and_background_parts_are_dropped() -> None:
    """Multipart state is per address and background parts never mutate it."""
    payload_a = source_info_payload(name="a")
    payload_fresh = source_info_payload(name="fresh")
    payload_background = source_info_payload(name="background")
    split_a = len(payload_a) // 2

    def handler_b(server: UDPServer, data: bytes, peer: tuple) -> None:
        selector = data[4] if len(data) > 4 else None
        if selector != 0x54:
            return

        request_number = len(server.requests)
        if request_number == 1:
            server.send(simple_datagram(source_info_payload(name="b0")), peer)
        else:
            server.send(
                source_multipart(
                    response_id=7,
                    total=2,
                    current=0,
                    payload=payload_fresh[:3],
                ),
                peer,
            )
            server.send(
                source_multipart(
                    response_id=7,
                    total=2,
                    current=1,
                    payload=payload_fresh[3:],
                ),
                peer,
            )

    server_b = UDPServer(handler_b)

    def handler_a(server: UDPServer, data: bytes, peer: tuple) -> None:
        assert data is not None
        server.send(
            source_multipart(
                response_id=7,
                total=2,
                current=0,
                payload=payload_a[:split_a],
            ),
            peer,
        )
        server_b.send(
            source_multipart(
                response_id=7,
                total=2,
                current=1,
                payload=payload_background[3:],
            ),
            peer,
        )
        server.send(
            source_multipart(
                response_id=7,
                total=2,
                current=1,
                payload=payload_a[split_a:],
            ),
            peer,
        )

    with server_b, UDPServer(handler_a) as server_a, A2S.from_ipv4(timeout=0.5) as client:
        first_b = client.info(server_b.address)
        assert first_b.name == "b0"

        info_a = client.info(server_a.address)
        assert info_a.name == "a"

        fresh_b = client.info(server_b.address)
        assert fresh_b.name == "fresh"


def test_custom_protocol_factory_is_used_by_constructors() -> None:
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

    with (
        UDPServer(_respond_info) as server,
        A2S.from_ipv4(timeout=0.5, protocol_factory=factory) as client,
    ):
        event = client.info(server.address)

    assert isinstance(event, ClientEventInfo)
    assert len(created) == 1
    assert created[0].calls == ["info"]
