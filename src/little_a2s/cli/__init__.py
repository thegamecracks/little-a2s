"""Command-line interface for little-a2s.

Run queries with ``python -m little_a2s HOST:PORT`` or call :func:`main`
in-process. By default the command queries INFO, PLAYER, and RULES, and it
supports ``text``, ``json``, and ``none`` output formats.

.. versionadded:: 1.0.0

"""

from ._main import main as main
