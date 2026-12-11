---
id: artifact-service
title: "Artifact service"
tags: [lecture-4]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 115-119"
links:
  - context-engineering
---

# Artifact service

Artifacts are **named, versioned binary data objects** managed by the Artifact Service: files, images, audio, binaries. Tied to a session **or persistent across user sessions**; storage, retrieval and versioning of large data; exchange between tools and agents; traceability and reproducibility.
Use cases: user uploads, generated reports (PDF, CSV, charts), intermediate binary results, persistent user data beyond key-value state.
In ADK: `GcsArtifactService` (Google Cloud Storage), `ctx.save_artifact()`, `load_artifacts` tool.
Exam: it does **not** synchronise agent state between instances and does **not** replace databases/object stores.
