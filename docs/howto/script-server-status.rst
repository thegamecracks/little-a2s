.. _script-server-status:

.. currentmodule:: little_a2s

How to script server status checks from the CLI
===============================================

To check server status from another program, run the CLI with
``--format json`` and ``--strict``. In strict mode the command exits 1 on the
first resolution or query failure and writes nothing to stdout. Without
``--strict``, it logs the failure to stderr but still exits 0, even if every
request failed. For the JSON schema and option details, see :doc:`/cli`.

Query one server
----------------

Run the CLI with JSON output and strict error handling:

.. code-block:: sh

   python -m little_a2s --format json --strict --timeout 2 HOST:PORT

The JSON object contains the keys ``info``, ``players``, and ``rules``. To
print the server name and population, pipe the output to ``jq``:

.. code-block:: sh

   python -m little_a2s --format json --strict HOST:PORT \
       | jq -r '"\(.info.name): \(.info.players)/\(.info.max_players) players"'

If you only need the server information, pass ``--no-players --no-rules`` to
skip the other requests.

Check several servers in a loop
-------------------------------

Save the following script as ``check-servers.sh`` and pass each ``HOST:PORT``
as an argument:

.. code-block:: sh

   #!/bin/sh
   set -eu

   for address in "$@"; do
       if output=$(python -m little_a2s --format json --strict --timeout 2 "$address"); then
           printf '%s\n' "$output" \
               | jq -r '"\(.info.name): \(.info.players)/\(.info.max_players) players"'
       else
           printf 'failed: %s\n' "$address" >&2
       fi
   done

Run the script with one or more addresses:

.. code-block:: sh

   sh check-servers.sh HOST:PORT OTHER_HOST:PORT

Because each query runs in an ``if`` condition, one failed server does not stop
the loop under ``set -e``. Strict mode makes a failed query exit non-zero so it
takes the ``else`` branch.
