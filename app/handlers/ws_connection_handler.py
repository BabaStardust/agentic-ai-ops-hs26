"""WebSocket connection handler – manages the lifecycle of chat connections."""

import asyncio
import base64
import contextlib
import json

import structlog
from fastapi import WebSocket, WebSocketDisconnect

from app.config import DEFAULT_AGENT_ID
from app.handlers.agent_team_handler import AgentTeamHandler, TurnTarget
from app.handlers.session_handler import session_handler

logger = structlog.get_logger(__name__)


class WebSocketConnectionHandler:
    """Manages active WebSocket connections and their message loops.

    A single instance is created at module level and shared by the
    WebSocket router.  Each incoming connection is tracked in
    ``_active_connections`` for potential future broadcasting.
    """

    def __init__(self) -> None:
        self._active_connections: dict[str, WebSocket] = {}

    async def handle(self, ws: WebSocket) -> None:
        """Handle the full lifecycle of a WebSocket chat connection.

        Protocol (JSON messages):
          Client → Server:  {"action": "select_agent", "agent_id": "..."}
          Client → Server:  {"action": "new_session"}
          Client → Server:  {"action": "switch_session", "session_id": "..."}
          Client → Server:  {"action": "message", "message": "...", "files": [...], "client_id": "..."}
          Client → Server:  {"message": "user text"}          (legacy shorthand)
          Server → Client:  {"type": "agent_ready",  "agent_id": "...", "session_id": "..."}
          Server → Client:  {"type": "partial|final", "author": "...", "content": "..."}
          Server → Client:  {"type": "session_switched", "agent_id": "...", "session_id": "...", "history": [...]}
          Server → Client:  {"type": "queued|started", "client_id": "...", "session_id": "..."}
          Server → Client:  {"type": "done", "session_id": "..."}

        Chat messages go into a per-connection queue and run one after the other
        in a background task, so agent and session switches are answered at once
        while a turn is running. Every turn keeps the agent and session it was
        sent to; its events carry that ``session_id``.
          Server → Client:  {"type": "error", "author": "system", "content": "..."}
        """
        await ws.accept()
        connection_id = str(id(ws))
        self._active_connections[connection_id] = ws

        # Each connection gets its own handler but shares the app-level
        # session handler so agent sessions persist across reconnections.
        handler = AgentTeamHandler(session_handler)

        try:
            await handler.create_agent_team_runner(DEFAULT_AGENT_ID)
        except Exception as e:
            logger.error("Failed to initialise agent on connect", connection_id=connection_id, error=str(e))
            try:
                await ws.send_json({"type": "error", "author": "system", "content": f"Agent init failed: {e}"})
            except Exception:
                pass
            self._active_connections.pop(connection_id, None)
            await ws.close()
            return

        logger.info("WebSocket connected", connection_id=connection_id, agent_id=DEFAULT_AGENT_ID)

        # Notify client which agent is active
        await ws.send_json({"type": "agent_ready", "agent_id": DEFAULT_AGENT_ID, "session_id": handler.session_id})

        turns: asyncio.Queue = asyncio.Queue()
        worker = asyncio.create_task(self._run_turns(ws, handler, turns, connection_id))

        try:
            while True:
                raw = await ws.receive_text()
                try:
                    data = json.loads(raw)
                except (json.JSONDecodeError, AttributeError):
                    data = {"message": raw.strip()}

                action = data.get("action", "message")

                # ── Agent switching ────────────────────────────────────
                if action == "select_agent":
                    await self._handle_select_agent(ws, handler, data, connection_id)
                    continue

                # ── New session ─────────────────────────────────────
                if action == "new_session":
                    await self._handle_new_session(ws, handler, connection_id)
                    continue

                # ── Switch to an earlier session ──────────────────────
                if action == "switch_session":
                    await self._handle_switch_session(ws, handler, data, connection_id)
                    continue

                # ── Chat message: queue it, the worker runs it ──────────
                await self._queue_message(ws, handler, data, turns, connection_id)

        except WebSocketDisconnect:
            logger.info("WebSocket disconnected", connection_id=connection_id)
        except Exception as e:
            logger.error("WebSocket error", connection_id=connection_id, error=str(e))
            try:
                await ws.send_json({"type": "error", "author": "system", "content": str(e)})
            except Exception:
                pass
        finally:
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker
            self._active_connections.pop(connection_id, None)

    async def _handle_select_agent(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        data: dict,
        connection_id: str,
    ) -> None:
        agent_id = data.get("agent_id", "").strip()
        if not agent_id:
            await ws.send_json({"type": "error", "author": "system", "content": "No agent_id provided."})
            return
        try:
            await handler.switch_agent(agent_id)
            await ws.send_json({
                "type": "agent_ready",
                "agent_id": agent_id,
                "session_id": handler.session_id,
                "history": await handler.current_history(),
            })
            logger.info("Agent switched", connection_id=connection_id, agent_id=agent_id)
        except ValueError as e:
            await ws.send_json({"type": "error", "author": "system", "content": str(e)})

    async def _handle_new_session(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        connection_id: str,
    ) -> None:
        try:
            session_id = await handler.create_new_session()
            await ws.send_json({"type": "agent_ready", "agent_id": handler.agent_id, "session_id": session_id})
            logger.info("New session created", connection_id=connection_id, session_id=session_id)
        except ValueError as e:
            await ws.send_json({"type": "error", "author": "system", "content": str(e)})

    async def _handle_switch_session(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        data: dict,
        connection_id: str,
    ) -> None:
        session_id = str(data.get("session_id", "")).strip()
        if not session_id:
            await ws.send_json({"type": "error", "author": "system", "content": "No session_id provided."})
            return
        try:
            history = await handler.switch_session(session_id)
        except ValueError as e:
            await ws.send_json({"type": "error", "author": "system", "content": str(e)})
            return
        await ws.send_json({
            "type": "session_switched",
            "agent_id": handler.agent_id,
            "session_id": handler.session_id,
            "history": history,
        })
        logger.info("Session switched", connection_id=connection_id, session_id=session_id)

    async def _queue_message(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        data: dict,
        turns: asyncio.Queue,
        connection_id: str,
    ) -> None:
        user_message = data.get("message", "").strip()
        client_id = data.get("client_id")
        raw_files = data.get("files", [])

        if not user_message and not raw_files:
            await ws.send_json({"type": "error", "author": "system", "content": "Empty message."})
            return

        # Decode base64 file data into bytes for the handler
        file_parts: list[dict] = []
        for f in raw_files:
            try:
                file_parts.append({
                    "name": f.get("name", "file"),
                    "mime": f.get("mime", "application/octet-stream"),
                    "data": base64.b64decode(f["data"]),
                })
            except Exception:
                logger.warning("Skipping malformed file attachment", name=f.get("name"))

        # Bind the message to the agent and session it was sent to.
        target = handler.prepare_turn(user_message, file_parts)
        await turns.put((user_message, file_parts, target, client_id))
        logger.info(
            "User message queued",
            connection_id=connection_id,
            message=user_message,
            file_count=len(file_parts),
            agent_id=target.agent_id,
            waiting=turns.qsize(),
        )
        await ws.send_json({"type": "queued", "client_id": client_id, "session_id": target.session_id})

    async def _run_turns(
        self,
        ws: WebSocket,
        handler: AgentTeamHandler,
        turns: asyncio.Queue,
        connection_id: str,
    ) -> None:
        """Run queued chat messages one after the other."""
        while True:
            user_message, file_parts, target, client_id = await turns.get()
            session = {"session_id": target.session_id}
            try:
                await ws.send_json({"type": "started", "client_id": client_id, **session})
                async for event_data in handler.stream_agent_response(
                    user_message, files=file_parts, target=target
                ):
                    await ws.send_json({**event_data, **session})
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error("Turn failed", connection_id=connection_id, error=str(e))
                with contextlib.suppress(Exception):
                    await ws.send_json({"type": "error", "author": "system", "content": str(e), **session})
            with contextlib.suppress(Exception):
                await ws.send_json({"type": "done", **session})


# Singleton instance used by the WebSocket router.
ws_connection_handler = WebSocketConnectionHandler()
