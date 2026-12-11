---
id: graph-workflow
title: "Graph-based workflow"
tags: [lecture-3]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 60-64"
links:
  - collaborative-workflow
  - dynamic-workflow
---

# Graph-based workflow

Workflow defined in code as a **directed graph** with the `Workflow` class. Nodes: AI agents, deterministic functions, tools, human input tasks, nested workflows. Possible paths are defined in advance.
- Conditional routing at runtime with `Event(route=...)`
- **`JoinNode`** waits for parallel branches and combines their outputs (dict keyed by node name)
- Cycles possible via conditional edges
- Data passed via events (`Event(output=...)`); output of a node = input of downstream nodes
- Shared session state independent of edges; no strict agent hierarchy
