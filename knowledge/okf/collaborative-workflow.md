---
id: collaborative-workflow
title: "Collaborative workflow (agent team)"
tags: [lecture-3]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 53-59"
links:
  - graph-workflow
  - dynamic-workflow
---

# Collaborative workflow (agent team)

**LLM-driven orchestration**: a coordinator agent dynamically delegates tasks to specialised sub-agents (each with own instructions, model, tools) and integrates the results. The execution sequence emerges at runtime; sequential or parallel.
Communication: top-down (tasks + context), bottom-up (results). **Context isolation**: sub-agents in task or single-turn mode run in separate session branches. Input/output schemas as data contracts. Siblings communicate **only via the parent** (no peer-to-peer).
