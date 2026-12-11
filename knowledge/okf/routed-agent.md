---
id: routed-agent
title: "RoutedAgent"
tags: [lecture-3]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 72-75"
links:
  - graph-workflow
---

# RoutedAgent

Selects one agent from a predefined set per invocation, via a **developer-defined routing function** (business logic or LLM). The selected agent runs alone; events go directly to the caller; no communication between candidates.
**Automatic failover**: if the selected agent fails before emitting events, the routing function is called again with error context.
Note: not found in google-adk 2.16.0 (installed version) – check the exam version 2.14.1.
