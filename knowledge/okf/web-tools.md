---
id: web-tools
title: "Web tools: google_search, url_context, load_web_page"
tags: [lecture-2]
source: "Agentic_AI_Ops_Day_1_and_2_final.pdf, slides 42-44"
links:
  - tools
---

# Web tools: google_search, url_context, load_web_page

`google_search` and `url_context` are **Gemini built-in tools**: executed inside the model, no local code. `load_web_page` is a regular **function tool** executed by the ADK runtime (requests + BeautifulSoup).
Gemini models before 3.0 cannot combine built-in tools with function calling; `GoogleSearchTool(bypass_multi_tools_limit=True)` works around it by wrapping search in a sub-agent.
