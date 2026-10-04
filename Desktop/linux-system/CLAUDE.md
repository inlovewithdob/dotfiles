# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

# Additional Rules

- If a system change affects the long-term structure described in `system/*.md`, propose a specific edit to the corresponding document and make it only after the user agrees.
- `sudo` requires a password, so do not run commands with root privileges yourself: show the command and ask the user to run it via `! sudo ...` so that the output lands in the session.
