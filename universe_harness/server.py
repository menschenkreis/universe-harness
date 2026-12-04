"""Standard-library HTTP + SSE server for Universe Harness."""
from __future__ import annotations

from datetime import datetime, timezone
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
from typing import Any
from urllib.parse import unquote, urlsplit

from universe_harness import __version__
from universe_harness.adapters import AdapterRegistry, build_default_registry
from universe_harness.config import load_config
from universe_harness.graph import UniverseSnapshot

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


class UniverseState:
    """Shared runtime state passed to HTTP request handlers."""

    def __init__(
        self,
        cfg: dict[str, Any],
        registry: AdapterRegistry,
        web_dir: Path,
        write_token: str | None = None,
    ) -> None:
        self.cfg = cfg
        self.registry = registry
        self.web_dir = web_dir.resolve()
        self.write_token = write_token or secrets.token_urlsafe(24)
        self.shutdown_event = threading.Event()

    def snapshot(self) -> UniverseSnapshot:
        """Collect a fresh UniverseSnapshot from all registered adapters."""
        nodes, edges, adapters = self.registry.collect_all(self.cfg)
        universe = self.cfg.get("universe") if isinstance(self.cfg.get("universe"), dict) else {}
        return UniverseSnapshot(
            universe=dict(universe),
            version=__version__,
            generated_at=datetime.now(timezone.utc).isoformat(),
            adapters=adapters,
            nodes=nodes,
            edges=edges,
        )


class UniverseHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that tracks a shutdown event for clean SSE exit."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], handler_cls: type[BaseHTTPRequestHandler], state: UniverseState) -> None:
        self.universe_state = state
        super().__init__(server_address, handler_cls)

    def shutdown(self) -> None:
        self.universe_state.shutdown_event.set()
        super().shutdown()


class UniverseHandler(BaseHTTPRequestHandler):
    """HTTP + SSE request handler for Universe Harness."""

    protocol_version = "HTTP/1.1"

    def __init__(self, *args: Any, quiet: bool = False, **kwargs: Any) -> None:
        self._quiet = quiet
        super().__init__(*args, **kwargs)

    @property
    def state(self) -> UniverseState:
        return self.server.universe_state  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:
        if not self._quiet:
            super().log_message(format, *args)

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: HTTPStatus, message: str) -> None:
        self._send_json(int(status), {"ok": False, "error": message})

    def _handle_sse(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self._send_security_headers()
        self.end_headers()

        try:
            payload = json.dumps(self.state.snapshot().to_dict())
            self.wfile.write(f"event: snapshot\ndata: {payload}\n\n".encode("utf-8"))
            self.wfile.flush()

            while not self.state.shutdown_event.wait(timeout=15.0):
                self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _resolve_static(self, raw_path: str) -> Path | None:
        rel = "index.html" if raw_path in ("", "/") else raw_path.lstrip("/")
        parts = [part for part in rel.split("/") if part]
        if any(part in ("..", ".") for part in parts):
            raise PermissionError("Path traversal rejected")
        candidate = (self.state.web_dir / "/".join(parts)).resolve()
        try:
            candidate.relative_to(self.state.web_dir)
        except ValueError as exc:
            raise PermissionError("Escaped web root") from exc
        if not candidate.is_file():
            return None
        return candidate

    def _handle_static(self, raw_path: str) -> None:
        try:
            file_path = self._resolve_static(raw_path)
        except PermissionError:
            self._send_error_json(HTTPStatus.FORBIDDEN, "Forbidden")
            return

        if file_path is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Not found")
            return

        data = file_path.read_bytes()
        content_type = _CONTENT_TYPES.get(file_path.suffix.lower(), "application/octet-stream")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        route = unquote(parsed.path)

        if route == "/api/health":
            universe = self.state.cfg.get("universe") if isinstance(self.state.cfg.get("universe"), dict) else {}
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "version": __version__,
                    "universe": str(universe.get("name") or "Starter Universe"),
                },
            )
            return

        if route == "/api/snapshot":
            self._send_json(HTTPStatus.OK, self.state.snapshot().to_dict())
            return

        if route == "/events":
            self._handle_sse()
            return

        self._handle_static(route)


def create_server(
    cfg: dict[str, Any] | None = None,
    web_dir: str | Path | None = None,
    registry: AdapterRegistry | None = None,
    quiet: bool = False,
) -> tuple[UniverseHTTPServer, UniverseState]:
    """Create and return a configured (UniverseHTTPServer, UniverseState) pair."""
    resolved_cfg = cfg if cfg is not None else load_config()
    resolved_web_dir = Path(web_dir) if web_dir is not None else Path(__file__).resolve().parent.parent / "web"
    resolved_registry = registry if registry is not None else build_default_registry()

    state = UniverseState(cfg=resolved_cfg, registry=resolved_registry, web_dir=resolved_web_dir)
    host = str(resolved_cfg.get("host") or "127.0.0.1")
    port = int(resolved_cfg.get("port") if resolved_cfg.get("port") is not None else 8995)

    handler_cls = partial(UniverseHandler, quiet=quiet)
    server = UniverseHTTPServer((host, port), handler_cls, state)  # type: ignore[arg-type]
    return server, state
