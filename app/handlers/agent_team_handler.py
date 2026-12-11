"""Handler for agent team management and orchestration."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import PurePosixPath

import structlog

from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.genai.types import Content, Part

from app import config
from app.agent_repo import get_agent
from app.handlers.agent_team_app import create_agent_app
from app.handlers.session_handler import (
    AUTO_PROMPTS,
    SESSION_TITLE_KEY,
    SessionHandler,
    session_history,
)
from app.context.artifacts.artifact_service_handler import artifact_service_handler
from app.context.memory.memory_bank_handler import memory_bank_handler

logger = structlog.get_logger(__name__)

# ADK stores artifacts whose name starts with "user:" per user instead of per
# session ({app}/{user}/user/{name} in GCS). Uploads therefore stay listed after
# a new session – e.g. when the in-memory session service loses its sessions on
# a server restart.
USER_ARTIFACT_PREFIX = "user:"


def upload_artifact_name(name: str) -> str:
    """Artifact name for an uploaded file: user-scoped, without any path."""
    base = PurePosixPath(name.replace("\\", "/")).name.strip() or "file"
    return f"{USER_ARTIFACT_PREFIX}{base}"


@dataclass(frozen=True)
class TurnTarget:
    """Where a chat message goes, fixed when it is queued.

    The user may switch agent or session while earlier messages still wait or
    run; each message keeps the agent, session and runner it was sent to.
    """

    agent_id: str
    session_id: str
    runner: Runner
    state_delta: dict | None = None


class AgentTeamHandler:

    def __init__(self, session_handler: SessionHandler) -> None:
        self._session_handler = session_handler
        self.session_id: str | None = None
        self.runner: Runner | None = None
        self.agent_id: str | None = None
        # True until the session has a title (set from the first real prompt).
        self._needs_title = False

    async def create_agent_team_runner(self, agent_id: str) -> str:
        """Set up a runner for *agent_id*, reusing any existing session."""
        try:
            agent = get_agent(agent_id)
            agent_app = create_agent_app(agent)

            session = await self._session_handler.get_or_create_session(
                app_name=agent_app.name,
                agent_id=agent_id,
            )

            self.session_id = session.id
            self.agent_id = agent_id
            self._needs_title = not session.state.get(SESSION_TITLE_KEY)

            runner_kwargs = dict(
                app=agent_app,
                session_service=self._session_handler.service,
                artifact_service=artifact_service_handler.service,
            )
            if memory_bank_handler.service is not None:
                runner_kwargs["memory_service"] = memory_bank_handler.service

            self.runner = Runner(**runner_kwargs)

            logger.info(
                "Created agent runner",
                agent_id=agent_id,
                session_id=self.session_id,
            )

        except KeyError:
            logger.error("Unknown agent requested", agent_id=agent_id)
            raise ValueError(f"Unknown agent: {agent_id}")
        except Exception as e:
            logger.error(
                "Failed to create agent runner",
                agent_id=agent_id,
                error=str(e),
            )
            raise

        return self.session_id

    async def switch_agent(self, agent_id: str) -> str:
        """Switch to a different agent, resuming its existing session."""
        logger.info("Switching agent", from_agent=self.agent_id, to_agent=agent_id)
        return await self.create_agent_team_runner(agent_id)

    async def create_new_session(self) -> str:
        """Reset the session for the current agent and return the new session_id."""
        if not self.agent_id:
            raise ValueError("No agent is currently active.")
        agent = get_agent(self.agent_id)
        agent_app = create_agent_app(agent)
        session = await self._session_handler.reset_session(
            app_name=agent_app.name,
            agent_id=self.agent_id,
        )
        self.session_id = session.id
        self._needs_title = True
        runner_kwargs = dict(
            app=agent_app,
            session_service=self._session_handler.service,
            artifact_service=artifact_service_handler.service,
        )
        if memory_bank_handler.service is not None:
            runner_kwargs["memory_service"] = memory_bank_handler.service
        self.runner = Runner(**runner_kwargs)
        logger.info("Created new session", agent_id=self.agent_id, session_id=self.session_id)
        return self.session_id

    async def current_history(self) -> list[dict]:
        """Chat history of the active session (answers that arrived while it was not shown)."""
        if not self.agent_id or not self.session_id:
            return []
        session = await self._session_handler.get_agent_session(
            app_name=f"{self.agent_id}_app", agent_id=self.agent_id, session_id=self.session_id
        )
        return session_history(session) if session else []

    async def switch_session(self, session_id: str) -> list[dict]:
        """Continue an earlier session of the current agent; returns its chat history."""
        if not self.agent_id:
            raise ValueError("No agent is currently active.")
        session = await self._session_handler.get_agent_session(
            app_name=f"{self.agent_id}_app", agent_id=self.agent_id, session_id=session_id
        )
        if session is None:
            raise ValueError(f"Session {session_id} not found for agent {self.agent_id}.")
        self._session_handler.activate(self.agent_id, session.id)
        self.session_id = session.id
        self._needs_title = not session.state.get(SESSION_TITLE_KEY)
        logger.info("Switched session", agent_id=self.agent_id, session_id=session.id)
        return session_history(session)

    def _title_delta(self, user_query: str, files: list[dict] | None) -> dict | None:
        """State delta that names the session after its first real prompt."""
        if not self._needs_title or user_query.strip() in AUTO_PROMPTS:
            return None
        title = " ".join(user_query.split()) or ", ".join(f.get("name", "file") for f in files or [])
        if not title:
            return None
        self._needs_title = False
        return {SESSION_TITLE_KEY: title[:60] + ("…" if len(title) > 60 else "")}

    @staticmethod
    def _build_user_content(
        text: str,
        files: list[dict] | None = None,
    ) -> Content:
        """Build a ``Content`` message from text and optional file attachments.

        Each file dict is expected to have:
          - ``name`` (str): filename
          - ``mime`` (str): MIME type
          - ``data`` (bytes): raw file bytes

        Text-decodable files (text/*, application/json, …) are inlined as
        text parts so the model can reason over them directly. Binary files
        are sent as ``inline_data`` parts.
        """
        parts: list[Part] = []

        _TEXT_MIME_PREFIXES = ("text/", "application/json", "application/xml",
                              "application/javascript", "application/x-yaml")

        if files:
            for f in files:
                mime: str = f.get("mime", "application/octet-stream")
                data: bytes = f["data"]
                name: str = f.get("name", "file")

                if any(mime.startswith(p) for p in _TEXT_MIME_PREFIXES):
                    # Decode to string so the LLM can read it directly
                    try:
                        decoded = data.decode("utf-8")
                    except UnicodeDecodeError:
                        decoded = data.decode("latin-1")
                    parts.append(Part(text=f"[File: {name}]\n{decoded}"))
                else:
                    # display_name becomes the artifact name in SaveFilesAsArtifactsPlugin;
                    # without it the plugin falls back to "artifact_<invocation>_<i>".
                    parts.append(Part(inline_data={
                        "mime_type": mime,
                        "data": data,
                        "display_name": upload_artifact_name(name),
                    }))

        if text:
            parts.append(Part(text=text))

        if not parts:
            parts.append(Part(text=""))

        return Content(parts=parts, role="user")

    async def _log_session(self, agent_id: str, session_id: str) -> None:
        """Fetch the session and log it in a structured way."""
        try:
            session = await self._session_handler.service.get_session(
                app_name=f"{agent_id}_app",
                user_id=config.USER_ID,
                session_id=session_id,
            )
            if session is None:
                return
            logger.info(
                "Session state after turn",
                session_id=session.id,
                app_name=session.app_name,
                user_id=session.user_id,
                event_count=len(session.events),
                state_keys=list(session.state.keys()),
                state=session.state,
                last_update_time=session.last_update_time,
            )
        except Exception:
            logger.warning("Failed to log session state", exc_info=True)

    async def get_agent_response(self, user_query: str, *, files: list[dict] | None = None) -> str:
        """Send a user query and return the final agent response text."""
        if not self.runner or not self.session_id:
            raise RuntimeError("Agent team runner has not been created yet.")

        user_message = self._build_user_content(user_query, files)

        try:
            final_response_text = ""
            for event in self.runner.run(
                user_id=config.USER_ID,
                session_id=self.session_id,
                new_message=user_message,
            ):
                if event.is_final_response() and event.content and event.content.parts:
                    final_response_text = "".join(
                        part.text for part in event.content.parts if part.text
                    )

            logger.info(
                "Received response from agent team",
                response_length=len(final_response_text),
            )
            await self._log_session(self.agent_id, self.session_id)
            return final_response_text

        except Exception as e:
            logger.error(
                "Failed to get response from agent team",
                error=str(e),
            )
            raise

    def prepare_turn(self, user_query: str, files: list[dict] | None = None) -> TurnTarget:
        """Bind a message to the current agent and session (call when it is queued)."""
        if not self.runner or not self.session_id or not self.agent_id:
            raise RuntimeError("Agent team runner has not been created yet.")
        return TurnTarget(
            agent_id=self.agent_id,
            session_id=self.session_id,
            runner=self.runner,
            state_delta=self._title_delta(user_query, files),
        )

    async def stream_agent_response(
        self,
        user_query: str,
        *,
        files: list[dict] | None = None,
        target: TurnTarget | None = None,
    ) -> AsyncGenerator[dict, None]:
        """Stream events from the agent runner via run_async.

        Yields dicts with keys: ``type`` (event kind) and ``content`` (text).
        Only events that carry textual content are yielded to the caller.

        Args:
            user_query: The user's text message.
            files: Optional list of dicts with keys ``name``, ``mime``, ``data`` (bytes).
            target: Agent/session the message was sent to (``prepare_turn``);
                defaults to the current one.
        """
        target = target or self.prepare_turn(user_query, files)
        user_message = self._build_user_content(user_query, files)
        # Text streamed so far per author. With SSE the model's partial events
        # carry only the new chunk; the UI shows the text so far, so it is
        # accumulated here. The closing non-partial event holds the whole text.
        streamed: dict[str, str] = {}
        # Parallel agents (research team) stream at the same time; only one is
        # shown live so the bubble does not flicker between their texts.
        live: str | None = None

        try:
            async for event in target.runner.run_async(
                user_id=config.USER_ID,
                session_id=target.session_id,
                new_message=user_message,
                state_delta=target.state_delta,
                run_config=RunConfig(streaming_mode=StreamingMode.SSE),
            ):
                # Extract text from event content parts (thoughts are not shown)
                if event.content and event.content.parts:
                    text = "".join(
                        part.text for part in event.content.parts if part.text and not part.thought
                    )
                    if not text:
                        continue
                    author = event.author or "agent"
                    if event.partial:
                        streamed[author] = streamed.get(author, "") + text
                        if live in (None, author):
                            live = author
                            yield {"type": "partial", "author": author, "content": streamed[author]}
                        continue
                    streamed.pop(author, None)
                    if live == author:
                        live = None
                    # "notice": a message shown as its own bubble while the turn
                    # continues (e.g. the YouTube agent's confirmation).
                    is_notice = (event.custom_metadata or {}).get("ui") == "notice"
                    yield {
                        "type": "notice" if is_notice
                        else "final" if event.is_final_response() else "partial",
                        "author": author,
                        "content": text,
                    }

        except Exception as e:
            logger.error("Streaming error", error=str(e))
            yield {"type": "error", "author": "system", "content": str(e)}
            return

        await self._log_session(target.agent_id, target.session_id)
    