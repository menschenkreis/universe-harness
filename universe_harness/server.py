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
from universe_harness.adapters import AdapterRegistry, build_default_registry, inspect_vault
from universe_harness.config import load_config, resolve_config_path
from universe_harness.graph import UniverseSnapshot
from universe_harness.onboarding import apply_onboarding, onboarding_metadata

_MAX_POST_BYTES = 262_144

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
        config_path: Path | None = None,
        write_token: str | None = None,
    ) -> None:
        self.cfg = cfg
        self.registry = registry
        self.web_dir = web_dir.resolve()
        self.config_path = (config_path or resolve_config_path()).resolve()
        self.base_dir = self.config_path.parent
        self.write_token = write_token or secrets.token_urlsafe(24)
        self.shutdown_event = threading.Event()
        self._cond = threading.Condition()
        self.revision = 1

    def notify_update(self) -> None:
        """Wake waiting SSE listeners to emit a fresh snapshot."""
        with self._cond:
            self.revision += 1
            self._cond.notify_all()

    def snapshot(self) -> UniverseSnapshot:
        """Collect a fresh UniverseSnapshot from all registered adapters."""
        cfg_with_anchor = {**self.cfg, "_base_dir": str(self.base_dir)}
        nodes, edges, adapters = self.registry.collect_all(cfg_with_anchor)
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

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        state: UniverseState,
    ) -> None:
        self.universe_state = state
        super().__init__(server_address, handler_cls)

    def shutdown(self) -> None:
        self.universe_state.shutdown_event.set()
        self.universe_state.notify_update()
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
            last_rev = self.state.revision
            payload = json.dumps(self.state.snapshot().to_dict())
            self.wfile.write(f"event: snapshot\ndata: {payload}\n\n".encode("utf-8"))
            self.wfile.flush()

            while not self.state.shutdown_event.is_set():
                with self.state._cond:
                    self.state._cond.wait_for(
                        lambda: self.state.shutdown_event.is_set() or self.state.revision != last_rev,
                        timeout=15.0,
                    )
                    current_rev = self.state.revision
                if self.state.shutdown_event.is_set():
                    break
                if current_rev != last_rev:
                    last_rev = current_rev
                    fresh = json.dumps(self.state.snapshot().to_dict())
                    self.wfile.write(f"event: snapshot\ndata: {fresh}\n\n".encode("utf-8"))
                else:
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
        cache_control = "no-cache"
        if file_path.name == "index.html":
            text = data.decode("utf-8").replace("__UNIVERSE_TOKEN__", self.state.write_token)
            data = text.encode("utf-8")
            cache_control = "no-store"

        content_type = _CONTENT_TYPES.get(file_path.suffix.lower(), "application/octet-stream")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(data)

    def _check_write_token(self) -> bool:
        token = self.headers.get("X-Universe-Token", "")
        if not token or not secrets.compare_digest(token, self.state.write_token):
            self._send_error_json(HTTPStatus.FORBIDDEN, "Invalid or missing X-Universe-Token")
            return False
        return True

    def _read_json_body(self) -> dict[str, Any] | None:
        raw_len = self.headers.get("Content-Length", "0").strip()
        try:
            length = int(raw_len)
        except ValueError:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Invalid Content-Length")
            return None
        if length < 0 or length > _MAX_POST_BYTES:
            self._send_error_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request body too large")
            return None
        raw_bytes = self.rfile.read(length) if length > 0 else b"{}"
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Malformed JSON payload")
            return None
        if not isinstance(parsed, dict):
            self._send_error_json(HTTPStatus.BAD_REQUEST, "JSON payload must be an object")
            return None
        return parsed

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

        if route == "/api/onboarding/state":
            meta = onboarding_metadata(self.state.cfg)
            universe = self.state.cfg.get("universe") if isinstance(self.state.cfg.get("universe"), dict) else {}
            meta["config_path"] = str(self.state.config_path)
            meta["vault_status"] = inspect_vault(universe.get("vault") or "./vault", base_dir=self.state.base_dir)
            self._send_json(HTTPStatus.OK, meta)
            return

        if route == "/events":
            self._handle_sse()
            return

        self._handle_static(route)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        route = unquote(parsed.path)

        if route != "/api/onboarding/complete":
            self._send_error_json(HTTPStatus.NOT_FOUND, "Not found")
            return

        if not self._check_write_token():
            return

        payload = self._read_json_body()
        if payload is None:
            return

        try:
            result = apply_onboarding(
                payload,
                config_path=self.state.config_path,
                base_dir=self.state.base_dir,
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
            return

        self.state.cfg = result["config"]
        self.state.notify_update()
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "result": {
                    "config_path": result["config_path"],
                    "hierarchy_path": result["hierarchy_path"],
                    "vault": result["vault"],
                    "universe": result["config"]["universe"],
                    "hierarchy": result["hierarchy"],
                },
                "snapshot": self.state.snapshot().to_dict(),
            },
        )


def create_server(
    cfg: dict[str, Any] | None = None,
    web_dir: str | Path | None = None,
    registry: AdapterRegistry | None = None,
    config_path: str | Path | None = None,
    quiet: bool = False,
) -> tuple[UniverseHTTPServer, UniverseState]:
    """Create and return a configured (UniverseHTTPServer, UniverseState) pair."""
    resolved_cfg_path = resolve_config_path(config_path)
    resolved_cfg = cfg if cfg is not None else load_config(resolved_cfg_path)
    resolved_web_dir = Path(web_dir) if web_dir is not None else Path(__file__).resolve().parent.parent / "web"
    resolved_registry = registry if registry is not None else build_default_registry()

    state = UniverseState(
        cfg=resolved_cfg,
        registry=resolved_registry,
        web_dir=resolved_web_dir,
        config_path=resolved_cfg_path,
    )
    host = str(resolved_cfg.get("host") or "127.0.0.1")
    port = int(resolved_cfg.get("port") if resolved_cfg.get("port") is not None else 8995)

    handler_cls = partial(UniverseHandler, quiet=quiet)
    server = UniverseHTTPServer((host, port), handler_cls, state)  # type: ignore[arg-type]
    return server, state
