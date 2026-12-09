"""Live-Test des Research-Teams gegen Gemini (braucht .env, ADC und den arXiv-MCP-Server).

    uv run python mcp_servers/arxiv/server.py &      # Port 8080
    uv run python scripts/live_research_team.py [timeout_sekunden]

Gibt jeden Schritt mit Zeitstempel aus und endet mit RESULT: OK, TIMEOUT oder ERROR.
"""

import asyncio
import sys
import time

from dotenv import load_dotenv

load_dotenv()

from google.adk.apps.app import App  # noqa: E402
from google.adk.artifacts import InMemoryArtifactService  # noqa: E402
from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.genai import types  # noqa: E402

from app.agent_repo.research_team import research_team  # noqa: E402

QUESTION = "Wie unterscheiden sich MCP und A2A, und welche Forschung gibt es dazu?"


async def run() -> dict:
    app = App(name="live_research_team", root_agent=research_team)
    sessions = InMemorySessionService()
    runner = Runner(app=app, session_service=sessions, artifact_service=InMemoryArtifactService())
    session = await sessions.create_session(app_name=app.name, user_id="live")
    start = time.time()
    message = types.Content(role="user", parts=[types.Part(text=QUESTION)])
    async for event in runner.run_async(user_id="live", session_id=session.id, new_message=message):
        parts = event.content.parts if event.content else []
        calls = [c.name for c in event.get_function_calls()]
        text = "".join(p.text or "" for p in parts)
        if calls or (text and not event.partial):
            print(f"{time.time() - start:6.0f}s [{event.author}] calls={calls} {text[:160]!r}", flush=True)
    final = await sessions.get_session(app_name=app.name, user_id="live", session_id=session.id)
    return final.state


def main() -> None:
    timeout = int(sys.argv[1]) if len(sys.argv) > 1 else 900
    start = time.time()
    try:
        state = asyncio.run(asyncio.wait_for(run(), timeout))
    except TimeoutError:
        print(f"RESULT: TIMEOUT nach {timeout}s")
        sys.exit(2)
    except Exception as exc:  # noqa: BLE001
        print(f"RESULT: ERROR {type(exc).__name__}: {exc}")
        sys.exit(1)
    print(f"\nTopic: {state.get('topic')}\nRevisionen: {state.get('revisions')}\n")
    print(f"Briefing:\n{state.get('draft', '')}\n")
    print(f"RESULT: OK in {time.time() - start:.0f}s")


if __name__ == "__main__":
    main()
