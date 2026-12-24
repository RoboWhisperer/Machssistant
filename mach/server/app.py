"""The HTTP server. It serves the panel and carries events to it.

Access: this machine is always allowed. Any other address needs the token that
scripts/remote.sh writes, given once as ?k=<token>. Without a token the server refuses
to bind to anything but loopback, so a mistake cannot put Mach on an open network.
"""

from __future__ import annotations

import asyncio
import secrets
import threading
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .. import config as config_mod
from ..daemon import Controller
from ..events import Bus

LOCAL_ADDRESSES = ("127.0.0.1", "::1", "localhost")


def allowed(host: str | None, supplied: str, token: str) -> bool:
    """May this client use the panel?"""
    if host in LOCAL_ADDRESSES:
        return True
    if not token:
        return False
    return secrets.compare_digest(supplied, token)


def supplied_token(request: Request | WebSocket) -> str:
    return (
        request.headers.get("x-mach-token")
        or request.query_params.get("k")
        or request.cookies.get("mach_token")
        or ""
    )


def same_site(origin: str | None, host: str | None) -> bool:
    """False for a page from another site that tries to drive the socket.

    The panel is served from this server, so its own Origin matches the Host it came from.
    Tools such as curl send no Origin at all, and they still need the token.
    """
    if not origin:
        return True
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    if not parts.netloc:
        return False
    # The panel is always served by this same server, so a real Origin repeats the Host.
    return parts.netloc.lower() == (host or "").lower()


def check_bind(cfg: config_mod.Config) -> None:
    """Refuse to sit on a network without a token."""
    if cfg.local_only or cfg.token:
        return
    raise SystemExit(
        "Mach: server.host is not local but there is no token. "
        f"Run `bash scripts/remote.sh`, or write a word to {cfg.token_path}."
    )


def create_app(cfg: config_mod.Config, bus: Bus, controller: Controller | None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):  # noqa: ANN202, ARG001
        # The bridge and the microphone publish from their own threads. They need this
        # loop to hand events to the browsers; without it the panel only saw history.
        bus.attach_loop(asyncio.get_running_loop())
        yield

    app = FastAPI(
        title="Mach", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    web = cfg.web_dir
    if web.exists():
        app.mount("/assets", StaticFiles(directory=str(web)), name="assets")

    token = cfg.token
    unlocked = ("/",)

    @app.middleware("http")
    async def guard(request: Request, call_next):  # noqa: ANN001, ANN202
        host = request.client.host if request.client else None
        if not allowed(host, supplied_token(request), token):
            return JSONResponse(
                {
                    "error": "this panel needs its token",
                    "hint": "open the link scripts/remote.sh printed, it ends in ?k=<token>",
                },
                status_code=401,
            )
        response: Response = await call_next(request)
        if token and request.query_params.get("k"):
            # The page's own assets and socket do not carry the query, so keep a cookie.
            response.set_cookie(
                "mach_token", token, max_age=30 * 24 * 3600, samesite="lax", path="/"
            )
        if request.url.path.startswith("/assets") or request.url.path in unlocked:
            response.headers["Cache-Control"] = "no-store"
        return response

    def page(name: str) -> Response:
        path = web / name
        if not path.exists():
            return JSONResponse({"error": f"web/{name} missing"}, status_code=500)
        return FileResponse(str(path), media_type="text/html")

    @app.get("/")
    def index() -> Response:
        return page("index.html")

    @app.get("/healthz")
    def healthz() -> Response:
        if controller is None:
            return JSONResponse({"state": bus.state.value, "mode": "ui-only"})
        return JSONResponse(controller.status())

    @app.get("/api/screen")
    def screen(limit: int = 2400) -> Response:
        """The Freebuff terminal now. Handy from SSH: curl localhost:8765/api/screen"""
        if controller is None:
            return JSONResponse({"text": "", "state": bus.state.value, "mode": "ui-only"})
        limit = max(200, min(20000, int(limit)))
        return JSONResponse({"text": controller.screen_text(limit), "state": bus.state.value})

    @app.post("/api/ask")
    async def ask(payload: dict[str, Any]) -> Response:
        text = str(payload.get("text") or "").strip()
        if not text:
            return JSONResponse({"error": "text required"}, status_code=400)
        if controller is None:
            return JSONResponse({"error": "no brain in this process"}, status_code=503)
        loop = asyncio.get_running_loop()
        loop.run_in_executor(None, controller.ask, text, "api")
        return JSONResponse({"queued": True})

    @app.post("/api/stop")
    def stop() -> Response:
        if controller:
            controller.stop()
        return JSONResponse({"stopped": True})

    @app.websocket("/ws")
    async def ws(socket: WebSocket) -> None:
        host = socket.client.host if socket.client else None
        if not allowed(host, supplied_token(socket), token):
            await socket.close(code=1008)
            return
        if not same_site(socket.headers.get("origin"), socket.headers.get("host")):
            await socket.close(code=1008)
            return
        await socket.accept()
        queue = bus.subscribe()
        await socket.send_json(bus.snapshot())
        done = asyncio.Event()

        async def pump() -> None:
            try:
                while True:
                    event = await queue.get()
                    await socket.send_json(event)
            except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError):
                pass
            finally:
                done.set()

        async def intake() -> None:
            try:
                while True:
                    message = await socket.receive_json()
                    kind = message.get("type")
                    if controller is None:
                        continue
                    if kind == "ask":
                        text = str(message.get("text") or "").strip()
                        if text:
                            loop = asyncio.get_running_loop()
                            loop.run_in_executor(None, controller.ask, text, "ui")
                    elif kind == "stop":
                        controller.stop()
                    elif kind == "ptt":
                        controller.push_to_talk(bool(message.get("on")))
            except (WebSocketDisconnect, RuntimeError, ValueError, asyncio.CancelledError):
                pass
            finally:
                done.set()

        tasks = [asyncio.create_task(coro()) for coro in (pump, intake)]
        try:
            await done.wait()
        finally:
            bus.unsubscribe(queue)
            for task in tasks:
                task.cancel()
            try:
                await socket.close()
            except (RuntimeError, WebSocketDisconnect):
                pass

    return app


def serve(cfg: config_mod.Config, bus: Bus, controller: Controller | None = None) -> None:
    import uvicorn  # noqa: PLC0415

    check_bind(cfg)
    app = create_app(cfg, bus, controller)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="warning", access_log=False)


def serve_in_thread(cfg: config_mod.Config, bus: Bus, controller: Controller | None) -> threading.Thread:
    check_bind(cfg)
    app = create_app(cfg, bus, controller)

    def run() -> None:
        import uvicorn  # noqa: PLC0415

        uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="warning", access_log=False)

    thread = threading.Thread(target=run, name="http", daemon=True)
    thread.start()
    return thread
