#!/usr/bin/env python3
"""CLI entrypoint for Universe Harness."""
from __future__ import annotations

import argparse
from pathlib import Path

from universe_harness.config import load_config, resolve_config_path
from universe_harness.server import create_server


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Universe Harness local server.")
    parser.add_argument("--config", default=None, help="Path to universe.config.json")
    parser.add_argument("--host", default=None, help="Host interface to bind (default from config)")
    parser.add_argument("--port", type=int, default=None, help="Port to listen on (default from config)")
    parser.add_argument("--quiet", action="store_true", help="Suppress per-request access logs")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config_path = resolve_config_path(args.config)
    cfg = load_config(config_path)
    if args.host:
        cfg["host"] = args.host
    if args.port is not None:
        cfg["port"] = args.port

    web_dir = Path(__file__).resolve().parent / "web"
    server, _state = create_server(cfg=cfg, web_dir=web_dir, config_path=config_path, quiet=args.quiet)
    host, port = server.server_address[:2]
    print(f"Universe Harness listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
