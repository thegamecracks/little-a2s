"""Run the little-a2s command-line interface.

This module provides the ``python -m little_a2s`` entry point. Arguments and
exit codes match :func:`little_a2s.cli.main`: the positional ``HOST:PORT``
selects the server, and the process exits 0 on success, 1 for a strict-mode
query failure, or 2 for invalid arguments.

.. versionadded:: 1.0.0

"""

from little_a2s.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
