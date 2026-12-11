---
id: dynamic-workflow
title: "Dynamic workflow"
tags: [lecture-3]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 65-70"
links:
  - graph-workflow
---

# Dynamic workflow

Workflow defined **programmatically**; the structure emerges at runtime.
- Nodes executed with **`ctx.run_node()`**; data passed explicitly with **`node_input`**, child output returned directly to the caller
- Loops, recursion, dynamically determined parallelism, nested orchestration
- **Automatic checkpointing**: interrupted workflows resume without repeating completed child nodes
- Session state available but not required for passing data
