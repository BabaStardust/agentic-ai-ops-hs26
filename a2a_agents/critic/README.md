# Summary Critic – A2A-Agent (Hands-on 5)

Externer Agent, der Zusammenfassungen bewertet (Treue, Abdeckung, Kürze, Klarheit).
Er läuft als eigener Dienst und spricht das A2A-Protokoll (Agent-Card unter
`/.well-known/agent-card.json`, JSON-RPC). Die Engine ruft ihn über den Agenten
«Summarizer + Review» (`summarizer_reviewed`) mit `RemoteA2aAgent` auf.

## Lokal

```bash
uv run python a2a_agents/critic/server.py
```

Agent-Card: <http://localhost:8001/.well-known/agent-card.json>. Die Engine nutzt
standardmässig `CRITIC_A2A_URL=http://localhost:8001`.

## Docker

```bash
docker build -t summary-critic a2a_agents/critic
```

```bash
docker run --rm -p 7860:7860 -e GOOGLE_GENAI_USE_VERTEXAI=FALSE -e GOOGLE_API_KEY=<key> summary-critic
```

## Hugging Face Space

Auf Hugging Face gibt es keine GCP-Credentials (ADC), darum nutzt der Kritiker dort einen
Gemini-API-Key aus Google AI Studio.

1. Neuen Space anlegen: SDK **Docker**, Sichtbarkeit **Private** (sonst kann jeder deinen
   API-Key-Kontingent verbrauchen).
2. In den Space hochladen: `Dockerfile`, `requirements.txt`, `server.py` und als `README.md`
   eine Datei mit diesem Header:
   ```yaml
   ---
   title: Summary Critic
   sdk: docker
   app_port: 7860
   ---
   ```
3. Unter *Settings → Variables and secrets*:
   - Secret `GOOGLE_API_KEY` = Gemini-API-Key
   - Variable `GOOGLE_GENAI_USE_VERTEXAI` = `FALSE`
   - Variable `PUBLIC_HOST` = `<user>-<space>.hf.space`
   - Variable `PUBLIC_PORT` = `443`, `PUBLIC_PROTOCOL` = `https`
4. In der Engine-`.env`:
   ```env
   CRITIC_A2A_URL=https://<user>-<space>.hf.space
   CRITIC_HF_TOKEN=<HF-Access-Token mit Leserecht>   # nur bei privatem Space
   ```
