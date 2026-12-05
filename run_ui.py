"""Start the local browser interface for Civilization Simulator."""

from __future__ import annotations

import argparse

from civilization_sim.web import serve


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the browser UI for the civilization simulator.")
    parser.add_argument("--host", default="127.0.0.1", help="Interface to bind (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default: 8000).")
    parser.add_argument("--seed", type=int, default=None, help="Use a repeatable simulation seed.")
    args = parser.parse_args()
    serve(args.host, args.port, args.seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
