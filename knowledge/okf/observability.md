---
id: observability
title: "Observability, monitoring and logging"
tags: [operations, exam]
source: "Agentic_AI_Operations_Drehbuch.pdf"
links:
  - agentic-ai-system
---

# Observability, monitoring and logging

Especially important for agentic AI because runs are non-deterministic, multi-step and distributed (agents, tools, MCP, A2A), agents take real actions (audit trail, governance), token costs can explode, quality and security problems (hallucinations, wrong tool use, prompt injection) must be detected, and latency spans many calls.
In the engine: structlog (console locally, JSON for Cloud Logging), OpenTelemetry → Cloud Trace, session logging after each turn.
