# Project Notes

The agent has been given read-only access to this directory (`AGENT_HOME`) and
only this directory. Every read goes through the local MCP filesystem server,
which rejects any path outside the allowed root — including `..` traversal and
symlinks that point out of the sandbox.

## Useful prompts to try

- `summarise notes.md`
- `what's in README.md?`
- `list the files you can see`

## Why this file exists

This is the simplest substrate the orchestrator can ground answers in. Replace
the contents with anything you want the agent to reason about: meeting notes,
a TODO list, a code snippet, a journal entry. The agent will read whichever
file you reference.
