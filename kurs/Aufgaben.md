# Hands-on-Aufgaben – Status

Abgabe aller Hands-ons: **3. Januar** (nicht benotet). Initial-Setup war bis 4. Dezember fällig.

| # | Aufgabe | Folie | Status |
|---|---|---|---|
| 0 | Initial-Setup: GCP-Projekt, Budget-Alert, gcloud, ADC, Bucket, API, `.env` | 5–6 | ⏳ offen – braucht dein GCP-Konto (siehe unten) |
| 0 | Engine clonen, Python 3.15.2, `uv sync` | 5 | ✅ erledigt |
| 1 | Simple Summarizer Agent + File-Upload | 29 | ✅ Code fertig (`app/agent_repo/summarizer_agent/`), Live-Test steht aus (braucht GCP) |
| 2 | Google Search + `url_context` + `load_web_page` | 44 | ✅ Code fertig, Vergleich der Tools steht aus (braucht GCP) |
| 3 | MCP Server (eigener oder bestehender), Dockerfile, Integration | 49–50 | ⏳ offen |
| 4 | Agent-Team für eigenen Use Case | 76 | ⏳ offen |
| 5 | Externer Kritik-Agent via A2A, Docker, Hugging Face | 81 | ⏳ offen |
| 6 | State und Session untersuchen | 104 | ⏳ offen |
| 7 | Memory Bank (VertexAIMemoryBank) | 114 | ⏳ offen |
| 8 | Artifact Service über GCS, Save-/Load-Tools für MD/PDF | 119 | ⏳ offen |
| 9 | RAG (Vertex AI RAG Engine) oder OKF | 124 | ⏳ offen |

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
