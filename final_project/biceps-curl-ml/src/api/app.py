"""FastAPI service.  uvicorn src.api.app:create_app --factory --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import asyncio
import json

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from src.api.schemas import CreateSessionRequest, FrameMessage, StartMessage, error_message
from src.api.sessions import SessionError, SessionManager
from src.config import load_config
from src.inference.model import load_classifier, read_metadata
from src.pose.estimator import create_estimator


def create_app(config: dict | None = None, classifier=None, estimator_factory=None) -> FastAPI:
    cfg = config or load_config()
    clf = classifier or load_classifier(cfg)
    factory = estimator_factory or (lambda: create_estimator(cfg["pose"]))
    manager = SessionManager(cfg, clf, factory)
    app = FastAPI(
        title="Biceps Curl Form Analysis",
        version=cfg["protocol_version"]
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:8080",
            "http://127.0.0.1:8080",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.manager, app.state.cfg, app.state.classifier = manager, cfg, clf
    major = cfg["protocol_version"].split(".")[0]

    @app.exception_handler(SessionError)
    async def _session_error(_, exc: SessionError):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=exc.status, content=error_message(exc.code, exc.detail))

    @app.get("/health")
    def health():
        return {"status": "ok", "protocol_version": cfg["protocol_version"], "model_version": clf.version,
                "model_kind": getattr(clf, "kind", None), "active_sessions": len(manager)}

    @app.get("/api/v1/model")
    def model_info():
        return {**clf.info(), "metadata": read_metadata(cfg)}

    @app.post("/api/v1/sessions", status_code=201)
    def create_session(req: CreateSessionRequest):
        return manager.create(None, req.exercise, req.camera.model_dump()).info()

    @app.get("/api/v1/sessions/{session_id}")
    def get_session(session_id: str):
        s = manager.get(session_id)
        return {**s.info(), "latency": s.pipeline.latency.stats()}

    @app.get("/api/v1/sessions/{session_id}/summary")
    def session_summary(session_id: str):
        return manager.get(session_id).pipeline.summary()

    @app.delete("/api/v1/sessions/{session_id}", status_code=204)
    def delete_session(session_id: str):
        manager.get(session_id)
        manager.delete(session_id)

    @app.websocket("/api/v1/analyze/{session_id}")
    async def analyze(ws: WebSocket, session_id: str):
        await ws.accept()
        try:
            session = manager.create(session_id)
        except SessionError as exc:
            await ws.send_json(error_message(exc.code, exc.detail))
            await ws.close(code=1013)
            return
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=int(cfg["api"]["frame_queue_size"]))

        async def worker():
            while True:
                msg = await queue.get()
                if msg is None:
                    return
                try:
                    res = await loop.run_in_executor(None, session.process, msg)
                    await ws.send_json(res)
                except SessionError as exc:
                    await ws.send_json(error_message(exc.code, exc.detail, frame_id=msg.get("frame_id")))
                except Exception as exc:  # keep the session alive on a bad frame
                    await ws.send_json(error_message("processing_error", str(exc), frame_id=msg.get("frame_id")))

        task = asyncio.create_task(worker())
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    data = json.loads(raw)
                    kind = data.get("type", "frame")
                    if kind == "start":
                        m = StartMessage(**data)
                        if m.protocol_version.split(".")[0] != major:
                            await ws.send_json(error_message("unsupported_protocol", f"Server speaks protocol {cfg['protocol_version']}."))
                            continue
                        session.camera = m.camera.model_dump()
                        await ws.send_json({"type": "session_started", "protocol_version": cfg["protocol_version"], **session.info()})
                    elif kind == "frame":
                        msg = FrameMessage(**data).model_dump()
                        if queue.full():                       # server is behind: drop the oldest frame, keep latency low
                            try:
                                queue.get_nowait()
                                session.dropped_frames += 1
                            except asyncio.QueueEmpty:
                                pass
                        queue.put_nowait(msg)
                    elif kind == "ping":
                        await ws.send_json({"type": "pong"})
                    elif kind == "end":
                        break
                    else:
                        await ws.send_json(error_message("unknown_type", f"Unknown message type '{kind}'."))
                except (ValidationError, ValueError, TypeError) as exc:
                    await ws.send_json(error_message("bad_message", str(exc)[:300]))
            await queue.put(None)
            await task
            await ws.send_json({"type": "summary", **session.pipeline.summary()})
            await ws.close()
        except WebSocketDisconnect:
            task.cancel()
        finally:
            if not task.done():
                task.cancel()
            session.close()

    return app
