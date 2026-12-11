# Agent Development Kit (ADK) - Project Context


## Use these references get access to the latest google adk version

- [llms.txt](https://google.github.io/adk-docs/llms.txt) - Summarized ADK documentation for LLMs with standard context windows
- [llms-full.txt](https://google.github.io/adk-docs/llms-full.txt) - Complete ADK documentation (32,994 lines) for LLMs with larger context windows

## Use these references get access to important docs and repos

- [Official ADK Documentation](https://google.github.io/adk-docs/)
- [ADK Python GitHub Repository](https://github.com/google/adk-python)


## Implementation guidelines

Implement everything such that it runs locally and in Google Cloud Run.


## Project map (what this fork adds)

The course status, findings and deviations from the slides are in `kurs/Aufgaben.md`.

| Area | Where | Notes |
|---|---|---|
| Agent registry | `app/agent_repo/agent_registry.py` | One entry per agent: `agent`, `label`, `description`, `icon` (emoji), optional `has_artifacts` / `has_rag`. The UI builds the agent list from it. |
| Model choice | `app/config.py` | Always build models with `model=config.default_llm()`. Default `gemini-4-hydrogen`, which exists only in the `eu` multi-region (`LLM_LOCATION=eu`); europe-west3 returns 404. |
| Backend | `app/handlers/` | FastAPI + WebSocket. One `asyncio.Queue` and worker per connection (`ws_connection_handler.py`); turns are bound to their session via `TurnTarget` (`agent_team_handler.py`). |
| Chat UI | `app/ui/` | Plain HTML/CSS/JS, «Felico Agentic Team» branding, dark mode. Bump `?v=` in `chat.html` after changing `chat.js` or `chat.css`. |
| Memory | `app/context/memory/` | Memory Bank for all agents via an `App` plugin. |
| RAG | `app/context/rag/` | Vertex AI RAG Engine (corpus in europe-west6). Uploads use one REST multipart call, not `rag.upload_file` (it hangs). |
| YouTube | `app/context/youtube/`, `app/agent_repo/youtube_agent/` | See below. |
| Evaluation | `evals/` | `adk eval` and `adk web evals --port 8765`; see `evals/README.md`. |
| Deployment | `deploy/`, `app/telemetry.py` | Cloud Build -> Cloud Run, structured logs to Cloud Logging, spans to Cloud Trace. |

### Agents

| Id | Icon | Purpose |
|---|---|---|
| `greeting_agent` | 👋 | Welcome and orientation. |
| `summarizer_agent` | 📝 | Summaries of text, uploads, web pages and arXiv papers (arXiv MCP server in `mcp_servers/arxiv/`). |
| `research_team` | 🧭 | Graph workflow: triage, parallel web/paper/OKF/RAG research, writer, reviewer. |
| `summarizer_reviewed` | 🔍 | Summary reviewed by an external critic over A2A (`a2a_agents/critic/`, `CRITIC_A2A_URL`). |
| `course_tutor` | 🎓 | Exam tutor answering from the OKF course knowledge base (`search_concepts`, `read_concept`). |
| `rag_agent` | 📚 | Answers from the RAG Engine corpus; documents are managed in the UI's RAG tab. |
| `youtube_agent` | 📺 | YouTube research: summary with timestamps, stored in the RAG corpus. |

### YouTube Research agent (new)

1. The user sends a YouTube link. The agent reads title and length and gives a deterministic
   time estimate (`BASE + PER * duration`, `youtube_tools.py`) and asks for confirmation.
   Videos of unknown length are rejected (fail closed).
2. After a yes, Gemini analyses the video directly (video understanding, no download) and
   returns a summary with timestamps.
3. The summary is stored as Markdown in the RAG corpus in a background task
   (`save_to_rag_in_background`), so the answer is not blocked. An older summary of the same
   video is replaced; if the upload reports an error, the agent checks whether the file
   exists before deleting the old one. The `rag_agent` and the research team can then
   search the video content.
4. The genai client is cached (`@cache` on `_genai_client()`); a fresh client per call closed
   too early.

### Chat UI and responsiveness (changed)

- **Message queue:** the input is never disabled. Messages sent during a running turn are
  queued on the server, shown as «queued» and run in order.
- **Instant agent and session switch:** switching does not wait for a running turn; the
  turn stays bound to its session and agent. On switch, the server sends the session
  history (`agent_ready` with `history`) and the UI renders it.
- **Streaming:** `RunConfig(streaming_mode=StreamingMode.SSE)`; text arrives as `partial`
  events, then one `final`. With parallel authors only one streams at a time; thought parts
  are dropped.
- **Agent status:** a badge under each agent icon: spinning ring while it works, green circle
  with check mark when done.
- **Static intro:** the greeting no longer calls the model (it took 20-50 s).
- **Safe markdown:** raw HTML is escaped; links and images only with safe URLs.
- WebSocket events: `queued`, `started`, `partial`, `notice`, `final`, `done`, `error`,
  `agent_ready`, `session_switched`; every turn event carries `session_id`.

## Working conventions

- Many files use CRLF line endings (e.g. `app/config.py`, the handlers, `chat.*`, this file);
  keep them.
- Tests need no GCP: `uv run pytest tests -p no:cacheprovider --no-cov`. Add a test for each
  behaviour change (`tests/test_ws_queue.py`, `test_streaming.py`, `test_youtube.py` show the
  patterns).
- Never commit `.env` or `.env.critic`.
- Cloud state: the Cloud Run services, images, buckets, Agent Runtime (Memory Bank) and RAG
  data were removed after submission (11 December 2026). To run against GCP again, recreate
  them as described in `README.md` and `kurs/Aufgaben.md`, then set `AGENT_ENGINE_ID`,
  `RAG_CORPUS`, the bucket and `CRITIC_A2A_URL` in `.env`.
