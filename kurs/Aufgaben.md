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
| 7 | Memory Bank | 114 | `preload_memory` + After-Agent-Callback `add_session_to_memory` | ✅ live: Memory Bank in europe-west3 angelegt und abgefragt |
| 8 | Artifact Service (GCS), Save/Load MD + PDF | 119 | `save_markdown_artifact`, `save_pdf_artifact`, `load_artifacts` | ✅ live: PDFs im GCS-Bucket, sichtbar im Artefakte-Reiter |
| 9 | RAG **oder** OKF | 124 | OKF: `knowledge/okf/` (22 Kurskonzepte) + Custom Tools `app/context/okf/` + Agent «Course Tutor»; im Agent-Team als dritter paralleler Zweig `knowledge_researcher`. **Zusätzlich RAG:** Korpus `RAG_Zuerich` (europe-west6), Tool `app/context/rag/rag_tools.py`, Agent «Dokumente (RAG)» und vierter Team-Zweig `rag_researcher` | ✅ offline getestet; RAG-Agent live getestet (11.12.) |

### Tag 2

| # | Aufgabe | Folie | Umsetzung | Status |
|---|---|---|---|---|
| 10 | ADK Runner untersuchen (mit Coding Agent) | 133 | – | ⬜ offen |
| 11 | Backend untersuchen: FastAPI und WebSocket-Push ans UI | 141 | – | ⬜ offen |
| 12 | Deploy on Cloud Run: `service.yaml`, `cloudbuild.yaml`, `Dockerfile`, Invoker-Check aus, skalieren | 160 | Kritiker läuft schon auf Cloud Run (Aufgabe 5); Engine noch nicht | ⬜ offen |
| 13 | GCP Logging, Metriken, Tracing, Audit Logs untersuchen; OpenTelemetry in ADK und GCP | 172 | – | ⬜ offen |
| 14 | Evaluation: Eval Set und Eval Case für einen Agenten, Lauf über `adk web` | 194 | – | ⬜ offen |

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
  zwischen 6 und 100 Sekunden, ein Aufruf mit Suchresultaten einmal 388 Sekunden. Keine Fehler,
  keine Quotenablehnung. Teams mit vielen Modellaufrufen sind dadurch langsam.
- Die Web-UI baut die WebSocket-Verbindung bei langen Antworten teils neu auf und springt dabei
  auf den Welcome-Agenten zurück (Basis-Code der Dozentin, nicht geändert).

App lokal starten (drei Terminals):

```bash
uv run python mcp_servers/arxiv/server.py
```

```bash
uv run python a2a_agents/critic/server.py
```

```bash
uv run uvicorn agentic_ai_main:app --port 8000
```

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

### Abweichungen zu den Folien
- `RoutedAgent` (Folie 72) gibt es in google-adk 2.16.0 nicht – darum kein Einsatz.
- `SequentialAgent` ist in ADK 2.16 deprecated; die A2A-Pipeline nutzt `Workflow`.
- Installiert ist google-adk **2.16.0**, die Prüfung bezieht sich auf **2.14.1**.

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
