"""Query an Arma 3 or DayZ server's required mods, DLC, and signatures."""

import sys

from little_a2s import A2S, Arma3Rules

HOST = "127.0.0.1"
PORT = 2302


def main() -> None:
    """Query the server and print its mods, DLC, and signatures."""
    with A2S.from_addr(HOST, PORT, timeout=2) as a2s:
        info = a2s.info()
        if info.folder.lower() not in ("arma3", "dayz"):
            print(
                f"{HOST}:{PORT} is not an Arma 3 or DayZ server (folder={info.folder!r})",
                file=sys.stderr,
            )
            raise SystemExit(1)

        try:
            rules = Arma3Rules.from_rules(a2s.rules())
        except (EOFError, ValueError) as e:
            print(f"Malformed Arma 3 rules: {e}", file=sys.stderr)
            raise SystemExit(1) from e

    for mod in rules.mods:
        kind = "DLC" if mod.dlc else "Mod"
        name = mod.name or f"Creator DLC ({mod.steam_id})"
        print(f"{kind:<3} {mod.steam_id:<10} {name}")

    print("Signatures:")
    for signature in rules.signatures:
        print(f"- {signature}")


if __name__ == "__main__":
    main()
