"""AI Food Concierge — MCP server for restaurant search, ranking, memory, and actions.

Runs as its own stdio process (`python -m food_concierge.server`), registered in
Claude Desktop; it is not imported by the FastAPI app. See
docs/fable5/build-plan-food-concierge.md.

Note: modules whose functions are decorated with @mcp.tool() must not use
`from __future__ import annotations` — PEP 563 stringized annotations break the
MCP SDK's signature inspection. Kept consistent across the whole package.
"""
