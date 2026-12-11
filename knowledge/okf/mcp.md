---
id: mcp
title: "Model Context Protocol (MCP)"
tags: [lecture-2]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 45-50"
links:
  - tools
  - a2a
---

# Model Context Protocol (MCP)

MCP servers expose tools, resources and prompts to AI agents via a **standardized interface**: no one-off integrations, plug-and-play, modular and maintainable agents.
Agents discover tools via MCP, select one, call the server, use the result in reasoning.

Protocol (spec 2026-07-28): MCP host (agent) with MCP client ↔ MCP server at endpoint `/mcp`. Transport **Streamable HTTP**, messages **JSON-RPC 2.0**. HTTP POST with a JSON-RPC request; response either a single JSON-RPC response or a **Server-Sent Events** stream.
In ADK: `McpToolset(connection_params=StreamableHTTPConnectionParams(url=...))`.

MCP connects an agent to *tools/data*; A2A connects *agents to agents*.
