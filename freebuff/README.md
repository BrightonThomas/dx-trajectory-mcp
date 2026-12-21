# Freebuff terminal demo

This uses Freebuff's own model and its saved `chat-messages.json`, not a copied
chat summary. The Desktop cloud recorder is a different system and is not used.

1. From this MCP folder, run `.\freebuff\start.ps1` in PowerShell.
   This launches the already installed Freebuff terminal app in this folder.
2. Approve this project's `.agents/mcp.json` when Freebuff asks. It starts only
   the local DX Python server. If a home-level DX entry overrides it, correct
   that entry yourself; the integration does not modify global configuration.
3. Run the small merger task in `examples/multi-source-data-merger/TASK.md`.
   Wait for the final task response before requesting analysis.
4. Enter `/skill:show-dx`, or say: "[DX_FREEBUFF_ANALYSIS] Use the show-dx
   skill's Freebuff workflow to analyze the completed task from its saved recording."

DX lists only this project's CLI chats and captures the selected chat ID.
The model applies the bundled V2 codebook; no model API or Ollama is called by DX.
Raw snapshots and HTML/JSON results are saved under `.dx/`. Source recordings
and task files are unchanged. No number of decisions is forced.

The configured Python path is specific to this machine. On another machine,
edit `.agents/mcp.json` to use a Python environment with the MCP package installed.

If the coding chat is full, open a new Freebuff chat in the same project and
ask it to analyze the completed task chat ID, not the new empty chat. Saved
recordings are read from disk; no history copying is required.
