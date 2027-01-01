little-a2s documentation
========================

.. meta::
   :description: A sync, async, and sans-I/O Python library for the Valve Source Query (A2S) protocol.

|pypi| |readthedocs| |release| |pytest| |pyright-lint| |ruff-check| |ruff-format|

.. |pypi| image:: https://img.shields.io/pypi/v/little-a2s?style=flat-square&logo=pypi
   :target: https://pypi.org/project/little-a2s/

.. |readthedocs| image:: https://readthedocs.org/projects/little-a2s/badge/?style=flat-square
   :target: http://little-a2s.readthedocs.io/

.. |release| image:: https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/release.yml?style=flat-square&logo=uv&label=release
   :target: https://docs.astral.sh/uv/

.. |pytest| image:: https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/pytest.yml?style=flat-square&logo=pytest&label=tests
   :target: https://docs.pytest.org/

.. |pyright-lint| image:: https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/pyright-lint.yml?style=flat-square&label=pyright
   :target: https://docs.astral.sh/ty/

.. |ruff-check| image:: https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/ruff-check.yml?style=flat-square&logo=ruff&label=lints
   :target: https://docs.astral.sh/ruff/

.. |ruff-format| image:: https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/ruff-format.yml?style=flat-square&logo=ruff&label=style
   :target: https://docs.astral.sh/ruff/

A sync + async + sans-I/O library for the Valve Source Query (A2S) protocol.

.. code-block:: python

   from little_a2s import A2S, AsyncA2S

   with A2S.from_addr("example.com", 27015, timeout=1) as a2s:
       print(a2s.info())
       print(a2s.players())
       print(a2s.rules())

   addr = ("127.0.0.1", 27015)
   async with asyncio.timeout(3), AsyncA2S.from_ipv4() as a2s:
       info = await a2s.info(addr)
       players = await a2s.players(addr)
       rules = await a2s.rules(addr)

Installation
------------

The minimum Python version required is **3.11**. No other dependencies are required.

This package can be installed from PyPI using one of the following commands:

.. code-block:: sh

   # Linux/MacOS
   python3 -m pip install little-a2s

   # Windows
   py -m pip install little-a2s

To install the development version of the library (requires Git), you can download
it from GitHub directly:

.. code-block:: sh

   pip install git+https://github.com/thegamecracks/little-a2s

Documentation
-------------

.. toctree::
   :maxdepth: 1
   :caption: Tutorials

   tutorials/query-your-first-server
   tutorials/query-servers-concurrently
   tutorials/trio-sans-io-client

.. toctree::
   :maxdepth: 1
   :caption: How-to guides

   howto/query-arma3-mods-and-dlc
   howto/script-server-status
   howto/migrate

.. toctree::
   :maxdepth: 1
   :caption: Explanation

   explanation/about-client-lifecycles
   explanation/about-hostname-resolution
   explanation/about-protocol-processing
   explanation/about-arma3-rules
   explanation/about-error-handling

.. toctree::
   :maxdepth: 1
   :caption: Reference

   compatibility
   reference/client-behaviour
   reference/protocol-behaviour
   reference/arma3-rules-format

.. toctree::
   :maxdepth: 2
   :caption: API Reference

   sync
   async
   protocol
   errors
   rules
   cli
