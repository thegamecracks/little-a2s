.. _hostname-resolution:

.. currentmodule:: little_a2s

Why can't I use hostnames with unconnected clients?
===================================================

.. meta::
   :description: Why little-a2s rejects hostnames for unconnected clients and how to resolve addresses yourself.

The proactor event loop doesn't like to resolve hostnames correctly when using
unconnected sockets. Don't ask me why it does that, but to avoid people falling
into this trap, the library will validate addresses with
:func:`~ipaddress.ip_address` and raise :exc:`AddressHostFormatError` if it's
a hostname.

This applies to clients created with :meth:`AsyncA2S.from_ipv4` and
:meth:`~AsyncA2S.from_ipv6`. The :meth:`AsyncA2S.from_addr` factory resolves
hostnames with :meth:`getaddrinfo() <asyncio.loop.getaddrinfo>` and connects
the underlying socket to the resolved destination, preserving IPv6 flow-info
and scope-id, so it doesn't apply here.

Test results
------------

Here were the test results I originally reported in
`opengsq/opengsq-python#51 <https://github.com/opengsq/opengsq-python/issues/51#issuecomment-3503920192>`_:

.. list-table::
   :header-rows: 1
   :widths: 14 14 14 14 14 30

   * - Event loop
     - Address
     - ``sendto(addr)``
     - ``local_addr``
     - ``remote_addr``
     - Responded?
   * - Proactor
     - IPv4
     - ✅
     - ❌
     - ❌
     - ❌
   * - Proactor
     - IPv4
     - ✅
     - ✅
     - ❌
     - ✅
   * - Proactor
     - IPv4
     - ✅
     - ❌
     - ✅
     - ✅
   * - Proactor
     - IPv4
     - ✅
     - ✅
     - ✅
     - ✅
   * - Proactor
     - IPv4
     - ❌
     - ❌
     - ✅
     - ✅
   * - Proactor
     - IPv4
     - ❌
     - ✅
     - ✅
     - ✅
   * - Proactor
     - Hostname
     - ✅
     - ❌
     - ❌
     - ❌
   * - Proactor
     - Hostname
     - ✅
     - ✅
     - ❌
     - ❌
   * - Proactor
     - Hostname
     - ✅
     - ❌
     - ✅
     - ⚠️
   * - Proactor
     - Hostname
     - ✅
     - ✅
     - ✅
     - ⚠️
   * - Proactor
     - Hostname
     - ❌
     - ❌
     - ✅
     - ✅
   * - Proactor
     - Hostname
     - ❌
     - ✅
     - ✅
     - ⚠️
   * - Selector
     - IPv4
     - ✅
     - ❌
     - ❌
     - ✅
   * - Selector
     - IPv4
     - ✅
     - ✅
     - ❌
     - ✅
   * - Selector
     - IPv4
     - ✅
     - ❌
     - ✅
     - ✅
   * - Selector
     - IPv4
     - ✅
     - ✅
     - ✅
     - ✅
   * - Selector
     - IPv4
     - ❌
     - ❌
     - ✅
     - ✅
   * - Selector
     - IPv4
     - ❌
     - ✅
     - ✅
     - ✅
   * - Selector
     - Hostname
     - ✅
     - ❌
     - ❌
     - ✅
   * - Selector
     - Hostname
     - ✅
     - ✅
     - ❌
     - ✅
   * - Selector
     - Hostname
     - ✅
     - ❌
     - ✅
     - ⚠️
   * - Selector
     - Hostname
     - ✅
     - ✅
     - ✅
     - ⚠️
   * - Selector
     - Hostname
     - ❌
     - ❌
     - ✅
     - ✅
   * - Selector
     - Hostname
     - ❌
     - ✅
     - ✅
     - ⚠️

- ✅: a response was received.
- ❌: the request timed out with no response.
- ⚠️: an error was raised, like an invalid address or lookup error.

:meth:`AsyncA2S.from_ipv4` and :meth:`~AsyncA2S.from_ipv6` uses
``local_addr=`` and leaves ``remote_addr=`` unset, so these rows apply:

.. list-table::
   :header-rows: 1
   :widths: 14 14 14 14 14 30

   * - Event loop
     - Address
     - ``sendto(addr)``
     - ``local_addr``
     - ``remote_addr``
     - Responded?
   * - Proactor
     - IPv4
     - ✅
     - ✅
     - ❌
     - ✅
   * - Proactor
     - Hostname
     - ✅
     - ✅
     - ❌
     - ❌
   * - Selector
     - IPv4
     - ✅
     - ✅
     - ❌
     - ✅
   * - Selector
     - Hostname
     - ✅
     - ✅
     - ❌
     - ✅

MRE script
----------

Taken from the
`original comment <https://github.com/opengsq/opengsq-python/issues/51#issuecomment-3503920192>`_:

.. admonition:: Minimal reproduction

   .. code-block:: python

      import asyncio, socket

      dest_ipv4 = ("23.137.105.24", 16261)
      dest_host = ("play.thegamecracks.xyz", 16261)

      request = b"\xff\xff\xff\xffTSource Engine Query\x00\xff\xff\xff\xff"
      local_addr = ("0.0.0.0", 0)

      async def main():
          await try_request(dest_ipv4, local_addr=None, remote_addr=None)
          await try_request(dest_ipv4, local_addr=local_addr, remote_addr=None)
          await try_request(dest_ipv4, local_addr=None, remote_addr=dest_ipv4)
          await try_request(dest_ipv4, local_addr=local_addr, remote_addr=dest_ipv4)
          await try_request(None, local_addr=None, remote_addr=dest_ipv4)
          await try_request(None, local_addr=local_addr, remote_addr=dest_ipv4)

          await try_request(dest_host, local_addr=None, remote_addr=None)
          await try_request(dest_host, local_addr=local_addr, remote_addr=None)
          await try_request(dest_host, local_addr=None, remote_addr=dest_host)
          await try_request(dest_host, local_addr=local_addr, remote_addr=dest_host)
          await try_request(None, local_addr=None, remote_addr=dest_host)
          await try_request(None, local_addr=local_addr, remote_addr=dest_host)

      async def try_request(addr, local_addr, remote_addr):
          print(f"  Sending to {addr}, {local_addr = }, {remote_addr = }")
          loop = asyncio.get_running_loop()

          try:
              transport, protocol = await loop.create_datagram_endpoint(
                  MyProtocol,
                  local_addr=local_addr,
                  remote_addr=remote_addr,
                  family=socket.AF_INET,
              )
          except ValueError as e:
              return print(f"    {e}")

          try:
              async with protocol, asyncio.timeout(1):
                  transport.sendto(request, addr)
                  response = await asyncio.shield(protocol.received_fut)
                  print(f"    {response.hex(':')}")
          except TimeoutError:
              print("    Timed out")
          except ValueError as e:
              print(f"    {e}")

          await asyncio.sleep(1)  # avoid spamming requests

      class MyProtocol(asyncio.DatagramProtocol):
          def __init__(self):
              loop = asyncio.get_running_loop()
              self.received_fut = loop.create_future()
              self.closed_fut = loop.create_future()

          def connection_made(self, transport):
              self.transport = transport

          def datagram_received(self, data, addr):
              self.received_fut.set_result(data)

          def connection_lost(self, exc) -> None:
              self.closed_fut.set_result(None)

          async def __aenter__(self):
              return self

          async def __aexit__(self, exc_type, exc_val, tb):
              self.transport.close()
              await asyncio.shield(self.closed_fut)

      print("With (implied) protactor event loop:")
      asyncio.run(main())

      print("With selector event loop:")
      asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
      asyncio.run(main())
