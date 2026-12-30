# little-a2s

[![PyPI version](https://img.shields.io/pypi/v/little-a2s?style=flat-square&logo=pypi)](https://pypi.org/project/little-a2s/)
[![Read the Docs status](https://readthedocs.org/projects/little-a2s/badge/?style=flat-square)](http://little-a2s.readthedocs.io/)
[![Release workflow status](https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/release.yml?style=flat-square&logo=uv&label=release)](https://docs.astral.sh/uv/)
[![pytest workflow status](https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/pytest.yml?style=flat-square&logo=pytest&label=tests)](https://docs.pytest.org/)
[![Typecheck workflow status](https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/pyright-lint.yml?style=flat-square&label=pyright)](https://docs.astral.sh/ty/)
[![Ruff check workflow status](https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/ruff-check.yml?style=flat-square&logo=ruff&label=lints)](https://docs.astral.sh/ruff/)
[![Ruff format workflow status](https://img.shields.io/github/actions/workflow/status/thegamecracks/little-a2s/ruff-format.yml?style=flat-square&logo=ruff&label=style)](https://docs.astral.sh/ruff/)

A sync + async + sans-I/O library for the Valve Source Query (A2S) protocol.

```py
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
```

Read [Query your first server][tutorial] for a guided introduction, or see the
[documentation] and [examples] directory to get started!

[tutorial]: https://little-a2s.rtfd.io/en/latest/tutorials/query-your-first-server.html
[documentation]: https://little-a2s.rtfd.io/
[examples]: https://github.com/thegamecracks/little-a2s/tree/main/examples

## Command-line interface

You can query a server without writing any Python:

```sh
python -m little_a2s 127.0.0.1:27015
python -m little_a2s --players --no-rules --format json example.com:27015
```

The CLI queries INFO, PLAYER, and RULES by default and prints text output. Use
`--goldsource` for Goldsource servers, `--strict` to fail on query errors, and
`-t`/`--timeout` to change the 1.0 second timeout. See the [CLI documentation]
for output formats, JSON fields, and exit codes.

[CLI documentation]: https://little-a2s.rtfd.io/en/latest/cli.html

## Installation

The minimum Python version required is **3.11**. No other dependencies are
required.

This package can be installed from PyPI using one of the following commands:

```sh
# Linux/MacOS
python3 -m pip install little-a2s

# Windows
py -m pip install little-a2s
```

To install the development version of the library (requires Git), you can
download it from GitHub directly:

```sh
pip install git+https://github.com/thegamecracks/little-a2s
```

## License

This project is written under the [MIT License].

[MIT License]: /LICENSE
