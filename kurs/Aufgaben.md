# Hands-on-Aufgaben – Status

Abgabe aller Hands-ons **beider Tage**: **3. Januar** (nicht benotet). Initial-Setup war bis 4. Dezember fällig.
Prüfung (15 Min, 1 A4-Seite): nur Stoff von Tag 1. Quelle: `Agentic_AI_Ops_Day_1_and_2_final.pdf`.

### Tag 1

| # | Aufgabe | Folie | Umsetzung | Status |
|---|---|---|---|---|
| 0 | Initial-Setup GCP (Projekt, Budget, ADC, Bucket, API, `.env`) | 5–6 | Projekt `agentic-ai-ops-hs26-ne`, Billing, Budget 50 CHF, ADC, Vertex AI API, Bucket `agentic-ai-eng-agentic-ai-ops-hs26-ne`, `.env` | ✅ erledigt |
| 1 | Summarizer + File-Upload | 29 | `app/agent_repo/summarizer_agent/` | ✅ Code, offline getestet |
| 2 | `google_search`, `url_context`, `load_web_page` | 44 | im Summarizer | ✅ Code, offline getestet |
| 3 | Eigener MCP-Server + Docker + Integration | 49–50 | `mcp_servers/arxiv/` (arXiv-API), `McpToolset` im Summarizer und Team | ✅ live gegen arXiv getestet; Docker-Image gebaut und gestartet |
| 4 | Agent-Team | 76 | `app/agent_repo/research_team/` – graphbasierter Workflow | ✅ offline getestet (3 Tests) |
| 5 | Externer Kritik-Agent via A2A, Docker, Hugging Face | 81 | `a2a_agents/critic/` + `summarizer_reviewed` (Workflow + `RemoteA2aAgent`) | ✅ deployed als privater Cloud-Run-Dienst `summary-critic` (statt HF, siehe unten), live end-to-end getestet |
| 6 | State und Session | 104 | `user:summary_preferences`, `{user:summary_preferences?}` in der Instruction, `output_key="last_summary"`; Session-Log nach jedem Turn | ✅ offline getestet |
| 7 | Memory Bank | 114 | Zuerst `preload_memory` + After-Agent-Callback im Summarizer; seit 11.12. für **alle** Agents über `MemoryPlugin` (`app/context/memory/memory_plugin.py`): liest vor dem ersten Modellaufruf, schreibt nach jedem Turn; gemeinsamer Scope `MEMORY_SCOPE` | ✅ live: Memory Bank in europe-west3 angelegt und abgefragt |
| 8 | Artifact Service (GCS), Save/Load MD + PDF | 119 | `save_markdown_artifact`, `save_pdf_artifact`, `load_artifacts` | ✅ live: PDFs im GCS-Bucket, sichtbar im Artefakte-Reiter |
| 9 | RAG **oder** OKF | 124 | OKF: `knowledge/okf/` (22 Kurskonzepte) + Custom Tools `app/context/okf/` + Agent «Course Tutor»; im Agent-Team als dritter paralleler Zweig `knowledge_researcher`. **Zusätzlich RAG:** Korpus `RAG_Zuerich` (europe-west6), Tool `app/context/rag/rag_tools.py`, Agent «Dokumente (RAG)» und vierter Team-Zweig `rag_researcher` | ✅ offline getestet; RAG-Agent live getestet (11.12.) |

### Tag 2

| # | Aufgabe | Folie | Umsetzung | Status |
|---|---|---|---|---|
| 10 | ADK Runner untersuchen (mit Coding Agent) | 133 | Befund unten | ✅ untersucht (mit Claude Code) |
| 11 | Backend untersuchen: FastAPI und WebSocket-Push ans UI | 141 | Befund unten; dabei Warteschlange und Streaming ergänzt | ✅ untersucht und erweitert |
| 12 | Deploy on Cloud Run: `service.yaml`, `cloudbuild.yaml`, `Dockerfile`, Invoker-Check aus, skalieren | 160 | Engine als Dienst `agentic-ai-engineering` (europe-west3) über Cloud Build; `allUsers` als Invoker; `maxScale` 2; Kritiker als eigener privater Dienst | ✅ live getestet (11.12., Revision `00002-txg`), danach abgeräumt |
| 13 | GCP Logging, Metriken, Tracing, Audit Logs untersuchen; OpenTelemetry in ADK und GCP | 172 | Befund unten | ✅ untersucht, live geprüft |
| 14 | Evaluation: Eval Set und Eval Case für einen Agenten, Lauf über `adk web` | 194 | `evals/` – Course Tutor, 4 Eval Cases, 3 Metriken | ✅ `adk eval` 4/4 bestanden; Lauf in der Web UI durchgeführt (11.12.) |

Tests ohne GCP ausführen:

```bash
uv run pytest tests -p no:cacheprovider --no-cov
```

### Aufbau des Agent-Teams (Aufgabe 4)

```
START → triage → route_request ─"direct"──→ direct_answer
                               └"research"→ web_researcher ──┐
                                          └→ paper_researcher ┴→ collect_research (JoinNode)
collect_research → compile_research → writer → reviewer → review_gate
review_gate ─"revise"→ writer (max. 1 Revision)   ─"done"→ publish
```

Graphbasiert, weil die Pfade vorab bekannt sind, die Recherche parallel laufen kann und die
Review-Schleife deterministisch begrenzt sein soll. Gezeigt werden: `Event(route=…)`,
parallele Zweige, `JoinNode`, Zyklus, Output-Schemas als Datenverträge, Shared State.

### Live-Test mit Gemini (9. Dezember)

| Agent | Ergebnis |
|---|---|
| Welcome | ✅ antwortet |
| Summarizer | ✅ State (Vorgaben), `load_web_page`, arXiv über MCP, PDF-Artefakt im GCS-Bucket, Memory Bank abgefragt |
| Summarizer in der Web-UI | ✅ Upload-Knopf, Reiter Artefakte/Memory, PDF erscheint im Artefakte-Reiter |
| Summarizer + Review (A2A) | ✅ externer Kritiker bewertet die Zusammenfassung (4/5 mit Tabelle); ab 10.12. gegen den privaten Cloud-Run-Dienst |
| Course Tutor | ✅ sucht und liest OKF-Konzepte, nennt Folienquelle |
| Research Team | ✅ (2. Lauf, 9.12. abends, 283 s): Triage erkennt MCP/A2A als KI-Protokolle, Web- und Paper-Recherche parallel, Writer, Reviewer genehmigt ohne Revision; Briefing mit TL;DR, Erkenntnissen und arXiv-Papers. Erster Lauf scheiterte an der Gemini-Latenz. Test: `scripts/live_research_team.py` |

Befunde und Korrekturen:
- Triage deutete «MCP und A2A» biologisch (Chemokin, Adenosin-Rezeptor) → Fachkontext in der Instruction ergänzt.
- Tutor liess die Quelle weg → Quellenangabe verbindlich gemacht.
- **Gemini-Latenz:** `gemini-3.5-flash` in `europe-west3` brauchte am 9.12. für eine Antwort «ok»
  zwischen 6 und 100 Sekunden, ein Aufruf mit Suchresultaten einmal 388 Sekunden; am 11.12. für
  dieselbe Frage 6 bis 117 Sekunden, unabhängig von der Denkstufe. Keine Fehler, keine
  Quotenablehnung. Seit 11.12. ist das Standardmodell `gemini-4-hydrogen` über die
  EU-Multi-Region `eu` (`LLM_LOCATION`): erste Antwort nach rund 5 Sekunden.
- Die Web-UI sprang bei langen Antworten auf den Welcome-Agenten zurück und war während einer
  Antwort gesperrt. Behoben (11.12.): Prompts kommen in eine Warteschlange, Agenten- und
  Session-Wechsel gehen sofort, Antworten werden gestreamt, ein Kreis unter dem Agenten-Symbol
  zeigt «arbeitet» oder «fertig».

App lokal starten (zwei Terminals; der Kritiker läuft auf Cloud Run, `CRITIC_A2A_URL` in `.env`):

```bash
uv run python mcp_servers/arxiv/server.py
```

```bash
uv run uvicorn agentic_ai_main:app --port 8000
```

Den Kritiker lokal statt auf Cloud Run starten: `uv run python a2a_agents/critic/server.py`
und `CRITIC_A2A_URL=http://localhost:8001` setzen.

### Aufgabe 5: Cloud Run statt Hugging Face (10. Dezember)

Hugging Face verlangt für Docker-Spaces auf Gratis-Hardware inzwischen ein PRO-Abo (402 beim
Anlegen). Der Kritiker läuft darum als eigener, **privater** Cloud-Run-Dienst in `europe-west3`:

- Dienst `summary-critic`, eigener Service-Account `summary-critic@…` mit `roles/aiplatform.user`,
  `--no-allow-unauthenticated` (ohne Token 403), `--max-instances 2`, skaliert auf null.
- Die App erkennt eine `*.run.app`-URL und schickt ein Google-ID-Token mit
  (`GoogleIdTokenAuth` in `summarizer_reviewed/agent.py`: Metadata-Server auf Cloud Run,
  lokal `gcloud auth print-identity-token`).
- Läuft die App selbst auf Cloud Run, braucht ihr Service-Account `roles/run.invoker` auf `summary-critic`.
- Der A2A-Gedanke bleibt erfüllt: eigener Dienst, eigene Agent Card, Aufruf nur über A2A.
- Das HF-Skript `scripts/deploy_critic_space.py` bleibt für den Fall eines PRO-Abos.
  Der Gemini-Key in `.env.critic` dient zum lokalen Test ohne GCP.

### Aufgabe 10: ADK Runner (11. Dezember)

- **Aufbau pro Agent:** `AgentTeamHandler.create_agent_team_runner` (`app/handlers/agent_team_handler.py`)
  holt den Agenten aus der Registry, packt ihn mit `create_agent_app` in eine `App` mit den Plugins
  `SaveFilesAsArtifactsPlugin` und `MemoryPlugin` und baut daraus einen `Runner` mit drei Services:
  Session (`InMemorySessionService` lokal, `VertexAiSessionService` auf Cloud Run), Artefakte
  (`GcsArtifactService`) und Memory (`VertexAiMemoryBankService`).
- **Ein Turn:** `runner.run_async(user_id, session_id, new_message, state_delta, run_config)` hängt die
  Nachricht als Event an die Session, ruft die Plugins (`before_model_callback`, `after_run_callback`),
  lässt den Agenten laufen (LLM-Aufrufe, Tools, bei `Workflow` die Knoten des Graphen) und liefert jedes
  Ergebnis als `Event` (Autor, Inhalt, `partial`, `state_delta`). Nicht-partielle Events landen über
  den Session-Service dauerhaft in der Session.
- **Streaming:** `RunConfig(streaming_mode=StreamingMode.SSE)` liefert Teil-Events (`partial=True`) mit
  dem jeweils neuen Textstück, danach ein Event mit dem ganzen Text.
- Der Runner ist zustandslos: Alles, was bleiben muss, liegt in Session, State, Memory und Artefakten.

### Aufgabe 11: Backend – FastAPI und WebSocket (11. Dezember)

- `app/api/fastapi_app.py` baut die App: statische UI unter `/static`, `/` liefert `chat.html`,
  REST unter `/api/v1` (`agent_router.py`: Agents, Sessions, Artefakte, Memories, RAG-Dateien),
  WebSocket unter `/api/v1/ws/chat`, dazu `/health`.
- `ws_connection_handler.py`: pro Verbindung ein `AgentTeamHandler`. Nachrichten kommen als JSON
  (`select_agent`, `new_session`, `switch_session`, `message`); Antworten werden als Events gepusht
  (`agent_ready`, `queued`, `started`, `partial`, `notice`, `final`, `done`, `error`).
- **Erweitert:** Chat-Nachrichten gehen in eine Warteschlange pro Verbindung, ein Hintergrund-Task
  arbeitet sie der Reihe nach ab. Jede Nachricht ist an Agent und Session gebunden, an die sie ging
  (`TurnTarget`), jedes Event trägt die `session_id`. So bleibt die Verbindung frei für Wechsel,
  während ein Agent arbeitet. Test: `tests/test_ws_queue.py`.

### Aufgabe 13: Logging, Metriken, Tracing, Audit Logs (11. Dezember)

- **Logging:** `structlog` schreibt auf Cloud Run JSON-Zeilen mit `severity` (`LOG_ENV=gcp`, automatisch
  über `K_SERVICE`), Cloud Run gibt sie an Cloud Logging weiter. Jeder Eintrag trägt
  `logging.googleapis.com/trace`, darum zeigt der Log Explorer «View trace». Live geprüft: Einträge der
  Revision `00002-txg` mit Trace-ID. Meldungen von Fremdbibliotheken kommen als `textPayload` ohne
  `severity`. Filter: `resource.type="cloud_run_revision" AND resource.labels.service_name="agentic-ai-engineering"`.
- **Tracing:** `app/telemetry.py` installiert einen OpenTelemetry-`TracerProvider` und exportiert über
  ADKs `get_gcp_exporters` per OTLP an Cloud Trace (`telemetry.googleapis.com`). ADK liefert die Spans
  `invoke_agent`, `generate_content` und `execute_tool` (GenAI-Konventionen), dazu FastAPI-, httpx-
  und requests-Spans. Auf Cloud Run immer an, lokal mit `OTEL_ENABLED=true`.
- **Metriken:** Cloud Run liefert Standardmetriken ohne eigenen Code (Anfragen, Latenz, Instanzen,
  CPU, Speicher) im Tab «Metrics» des Dienstes und im Metrics Explorer. Log-basierte Metriken sind
  keine angelegt; ein Kandidat wäre die Zahl der `Turn failed`-Einträge.
- **Audit Logs:** Admin-Activity-Logs sind immer an und zeigen die Änderungen der letzten Tage,
  z. B. `EnableService`, `SetIamPolicy`, `CreateBuild`, `Services.SetIamPolicy` (Invoker für `allUsers`)
  und `MemoryBankService.GenerateMemories`. Data-Access-Logs sind nicht aktiviert (keine
  `auditConfigs` in der IAM-Policy); einschalten unter IAM → Audit Logs, kostet Log-Volumen.

### Aufgabe 14: Evaluation (11. Dezember)

Eval Set für den Course Tutor in `evals/` (Anleitung und Kriterien in `evals/README.md`):
4 Eval Cases (State-Präfixe, PreloadMemory vs. LoadMemory, A2A in ADK, Frage ausserhalb des Kurses),
geprüft mit `tool_trajectory_avg_score` (`search_concepts` → `read_concept`, `IN_ORDER`, Argumente
ignoriert), `final_response_match_v2` und `rubric_based_final_response_quality_v1` (Deutsch,
Folienquelle oder Absage, knapp). Richter: `gemini-3.5-flash`, ein anderes Modell als das geprüfte.
**Ergebnis mit `adk eval`: 4/4 bestanden, alle Metriken 1.0.**

Lauf über die Web UI (`PYTHONPATH=. uv run adk web evals --port 8765`, Reiter «Evals», Run All):
- Die Web UI liest `test_config.json` nicht. Für `final_response_match_v2` schickt sie in
  ADK 2.16.0 nur eine Schwelle, ADK lehnt das ab (`expects a criterion of type
  LlmAsAJudgeCriterion`) – diese Metrik läuft nur über `adk eval`.
- Mit `Response Match` (ROUGE-1, Schwelle 0.7): 0/4 bestanden (0.65, 0.60, 0.48, 0.33). Die
  Antworten sind inhaltlich richtig, aber anders formuliert als die Referenz; Wortüberlappung
  misst das schlecht. Befund: für Freitext einen semantischen Richter verwenden.
- Die Web UI zeigt zusätzlich Aufwand pro Fall: 2–3 Tool-Aufrufe, 2–3 Modellaufrufe,
  2300–4000 Tokens, 3–9 Sekunden.

### Abweichungen zu den Folien
- `RoutedAgent` (Folie 72) gibt es in google-adk 2.16.0 nicht – darum kein Einsatz.
- `SequentialAgent` ist in ADK 2.16 deprecated; die A2A-Pipeline nutzt `Workflow`.
- Installiert ist google-adk **2.16.0**, die Prüfung bezieht sich auf **2.14.1**.

## Cloud abgeräumt (11. Dezember)

Nach der Abgabe wurden im Projekt `agentic-ai-ops-hs26-ne` gelöscht: die Cloud-Run-Dienste
`agentic-ai-engineering`, `summary-critic` und `arxiv-mcp`, beide Image-Repositories, die
Agent Runtime mit Memory Bank, alle Dateien im RAG-Korpus `RAG_Zuerich` sowie die vier
Buckets (Artefakte, Cloud-Build-Quellen und -Logs). Die Konfiguration in `deploy/` bleibt;
ein neues Deployment braucht wieder Bucket, Agent Runtime, RAG-Korpus und die IDs in `.env`.

## Was du selbst machen musst (GCP)

Das kann Claude nicht übernehmen (Login, Billing, Zahlungsmittel):

1. GCP-Projekt anlegen, Billing-Account verknüpfen, **Budget-Alert** setzen (z. B. 50 $/Monat; 50/90/100 %).
2. Google Cloud CLI installieren:
   ```bash
   brew install --cask gcloud-cli
   ```
3. Anmelden und ADC erzeugen:
   ```bash
   gcloud init
   gcloud auth application-default login
   gcloud auth application-default set-quota-project <PROJECT_ID>
   ```
4. Danach kann Claude Bucket, API und `.env` erledigen:
   ```bash
   gcloud services enable aiplatform.googleapis.com --project=<PROJECT_ID>
   gcloud storage buckets create gs://agentic-ai-eng-<PROJECT_ID> --project=<PROJECT_ID> --location=europe-west3 --uniform-bucket-level-access
   cp .env.example .env   # PROJECT_ID, Bucket, ADC-Pfad eintragen
   ```
5. Starten und testen:
   ```bash
   uv run uvicorn agentic_ai_main:app --reload --port 8000
   ```
   → <http://localhost:8000>, Agent «Summarizer» wählen, Datei hochladen bzw. URL schicken.

## Testideen Hands-on 2 (Vergleich der Web-Tools)

| Prompt | Erwartetes Tool |
|---|---|
| «Fasse <https://adk.dev/> zusammen» | `url_context` |
| «Lies die Seite mit load_web_page und fasse sie zusammen: <URL>» | `load_web_page` (Function Tool, läuft lokal, liefert Rohtext) |
| «Was ist neu in Google ADK 2.16?» | `google_search` |

Unterschiede: `google_search` und `url_context` sind **Gemini-Built-in-Tools** (laufen im Modell,
kein lokaler Code); `load_web_page` ist ein **FunctionTool**, das ADK lokal ausführt (requests +
BeautifulSoup) – sichtbar als `function_call`/`function_response` in der Session. Gemini 3+ erlaubt
Built-in-Tools zusammen mit Function Calling; bei älteren Modellen bräuchte `GoogleSearchTool`
`bypass_multi_tools_limit=True`.
