---
id: session-state
title: "Session and state (short-term memory)"
tags: [lecture-4]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 99-104"
links:
  - memory-bank
---

# Session and state (short-term memory)

Short-term memory is available during **one** conversation.
**Session**: container for one user–agent conversation; chronological list of events (user messages, agent responses, tool actions), state, `lastUpdateTime`.
**State**: the agent's scratchpad; serializable key-value pairs – preferences, task progress, accumulated information, decision flags.
State prefixes: none = session, `user:` = across the user's sessions, `app:` = all users, `temp:` = current invocation only. Instructions can read state with `{key}` / `{key?}`; `output_key` stores an agent's response.
