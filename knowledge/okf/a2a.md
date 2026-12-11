---
id: a2a
title: "Agent-to-Agent protocol (A2A)"
tags: [lecture-3]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 77-81"
links:
  - mcp
---

# Agent-to-Agent protocol (A2A)

Standard for agent-to-agent communication **across system boundaries**: exchange of tasks, context and results between agent systems of different organisations and frameworks.
Capabilities: interoperability, decoupled integration, secure communication (authentication, policies), delegation to specialised external agents.
Benefits: ecosystem-level collaboration, reuse of capabilities, future-proof standard layer.
In ADK: expose with `to_a2a(agent)` (agent card at `/.well-known/agent-card.json`), consume with `RemoteA2aAgent`.
