---
id: memory-bank
title: "Memory Bank (long-term memory)"
tags: [lecture-4]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 105-114"
links:
  - session-state
  - rag
---

# Memory Bank (long-term memory)

Long-term memory survives sessions and restarts. Use case: start a new session (agent stuck, new topic) but keep knowledge from earlier sessions.
Uses: long-term personalisation per identity, LLM-driven knowledge extraction, dynamic and evolving context.
**RAG is static and external; Memory Bank evolves** with context provided by the agent.
VertexAIMemoryBank: generate memories (LLM), add direct memories, retrieve with **`PreloadMemory`** (always at the start of each turn, like a callback) or **`LoadMemory`** (when the agent decides it is useful), manage memories.
Vertex AI Memory Bank is built on Vertex AI Agent Engine (Agent Runtime).
