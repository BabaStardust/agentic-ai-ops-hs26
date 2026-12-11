"""WebSocket chat: messages are queued; switches are answered while a turn runs."""

import asyncio
import threading
from types import SimpleNamespace

from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from app.handlers import ws_connection_handler as ws_module

# Released by the test: until then the fake agent's turn "thinks".
release = threading.Event()


class FakeHandler:
    """Stands in for AgentTeamHandler: no model, a turn that waits for `release`."""

    def __init__(self, _session_handler):
        self.agent_id = None
        self.session_id = None

    async def create_agent_team_runner(self, agent_id):
        self.agent_id, self.session_id = agent_id, f"s-{agent_id}"

    async def switch_agent(self, agent_id):
        await self.create_agent_team_runner(agent_id)

    async def current_history(self):
        return []

    def prepare_turn(self, user_query, files=None):
        return SimpleNamespace(agent_id=self.agent_id, session_id=self.session_id)

    async def stream_agent_response(self, user_query, *, files=None, target=None):
        while not release.is_set():
            await asyncio.sleep(0.01)
        agent_id = target.agent_id
        yield {"type": "final", "author": agent_id, "content": f"answer to {user_query}"}


def _client(monkeypatch):
    monkeypatch.setattr(ws_module, "AgentTeamHandler", FakeHandler)
    app = FastAPI()

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        await ws_module.ws_connection_handler.handle(ws)

    return TestClient(app)


def test_switch_is_answered_while_turn_runs_and_messages_queue(monkeypatch):
    release.clear()
    with _client(monkeypatch).websocket_connect("/ws") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "agent_ready"
        first_session = ready["session_id"]

        ws.send_json({"action": "message", "message": "one", "client_id": "m1"})
        ws.send_json({"action": "message", "message": "two", "client_id": "m2"})
        ws.send_json({"action": "select_agent", "agent_id": "rag_agent"})

        # The switch is confirmed although the first turn has not finished.
        got = []
        while True:
            msg = ws.receive_json()
            got.append(msg)
            if msg["type"] == "agent_ready":
                break
        assert msg["agent_id"] == "rag_agent"
        assert not any(m["type"] == "done" for m in got)
        assert [m["client_id"] for m in got if m["type"] == "queued"] == ["m1", "m2"]

        release.set()
        rest = []
        while sum(m["type"] == "done" for m in rest) < 2:
            rest.append(ws.receive_json())

    # Both queued turns ran in order, in the session they were sent to.
    started = [m["client_id"] for m in got + rest if m["type"] == "started"]
    answers = [m for m in rest if m["type"] == "final"]
    assert started == ["m1", "m2"]
    assert [a["content"] for a in answers] == ["answer to one", "answer to two"]
    assert all(m["session_id"] == first_session for m in rest if "session_id" in m)
