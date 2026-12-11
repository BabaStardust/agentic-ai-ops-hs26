---
id: context-engineering
title: "Context engineering and context rot"
tags: [lecture-4]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 87-95"
links:
  - session-state
  - memory-bank
  - artifact-service
  - rag
  - okf
---

# Context engineering and context rot

Context = all information in the context window (text, images, audio) used to generate the next output. Context engineering = deciding **what** enters this limited window and **how** it is structured.
Why, despite million-token windows: **context rot** – quality drops with context length (signal-to-noise falls, attention less effective, long-range dependencies weaken) and costs rise.
Context sources: system prompt, conversation history, tool definitions, memory service, artifact service, RAG service, OKF service, APIs via MCP, custom knowledge bases.
Database = raw structured data; knowledge base = processed, contextualised information (semantics, relationships, embeddings, metadata).
