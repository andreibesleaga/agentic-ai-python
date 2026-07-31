# Agent Home

This directory is the sandbox root for the Ch13 §13.10 personal agent. The MCP
filesystem server in `src/fs_mcp.py` is launched bound to this path and refuses
to read anything outside it. Treat the contents as the agent's "world":
whatever lives here is fair game, nothing else is reachable.
