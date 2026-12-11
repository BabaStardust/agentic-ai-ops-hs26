---
id: okf
title: "Open Knowledge Format (OKF)"
tags: [lecture-4]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 122-124"
links:
  - rag
  - context-engineering
---

# Open Knowledge Format (OKF)

Open standard for interconnected, structured domain knowledge: **Markdown content + YAML metadata + semantic links**. Enables agent-driven knowledge discovery and **progressive context loading**. Can complement or replace vector RAG.
Advantages: no embeddings or vector DB, explicit relationships and provenance, human-readable, portable, version-controlled.
In ADK: no native support yet – integrate with custom function tools or a custom `BaseToolset`. This knowledge base is itself an OKF-style corpus.
