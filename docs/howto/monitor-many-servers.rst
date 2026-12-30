.. _monitor-many-servers:

.. currentmodule:: little_a2s

How to monitor many servers from one async client
=================================================

If you query many servers from a long-lived asyncio application, reuse one
unconnected :class:`AsyncA2S` client for each IP address family instead of
creating a connected client per server. This recipe queries a list of servers
concurrently, applies a per-server timeout, and reports failures without
stopping the other queries.

Query many servers concurrently
-------------------------------

The server list uses IP literals so the script can choose the IPv4 or IPv6
client with ``ipaddress.ip_address(host).version``. If your configuration uses
hostnames, resolve them to IP addresses first. The complete script is available
at ``examples/monitor_servers.py``:

.. literalinclude:: ../../examples/monitor_servers.py
   :language: python

Each server's INFO and PLAYER requests share one ``asyncio.timeout`` boundary.
A timeout, socket error, or little-a2s :class:`Error` for one server is printed
to stderr and does not cancel the other tasks. The recipe does not retry failed
servers; the client already retries challenged requests, and any retry policy
belongs to your application.

The ``AsyncExitStack`` closes the shared clients after all tasks finish. Client
startup happens before the per-server timeouts, so place your own timeout
around the ``AsyncExitStack`` if binding startup matters. See
:doc:`/explanation/about-client-lifecycles` for timeout placement and shutdown
behavior.

To poll continuously, wrap the task group in a loop with
``await asyncio.sleep(interval)`` between passes.

.. seealso::

   For a long-lived Discord bot that shares async clients across many game
   server protocols, see `ministatus
   <https://github.com/thegamecracks/ministatus>`_.
