# DX — decision analysis for coding agents

DX is a proof-of-concept MCP server that analyzes a coding agent's recorded task.
The connected agent's model applies Codebook V2 (D1–D8 and Explicit/Contextual
visibility). DX saves an HTML report with supporting evidence and a JSON record.
DX does not call a separate model service.

## Codex terminal

This is the verified demo workflow. A ChatGPT conversation is not the same as
a locally recorded Codex terminal session.

### Setup

For a fresh installation, clone this repository and install the package in your
Python 3.11+ environment:

```text
git clone https://github.com/BrightonThomas/dx-trajectory-mcp.git
cd dx-trajectory-mcp
python -m pip install .
```

Merge [the Codex configuration example](examples/codex-config.toml) into your
Codex configuration, replacing the Python and project paths. Use the same
Python environment where you installed DX. Keep each argument as a separate
list entry. Preserve your other settings.

For an existing working setup, skip installation. Open Codex **in this folder**,
trust the project if prompted, and check that `/mcp` shows DX with tools available:

```text
codex -C "/absolute/path/to/this/repository"
```

### Run and analyze

Give Codex this task:

> Read examples/multi-source-data-merger/TASK.md and implement the task in that
> folder. Keep the inputs and checker unchanged. Run the supplied checker and
> briefly report the result. No extra features or tests are needed.

After the task finishes, use the same session:

```text
$show-dx
```

The skill asks DX to read that session's actual saved recording, including
visible messages, tool arguments, code patches and outputs. It does not ask
the model to recreate the transcript. Hidden reasoning is not used.

Codex normally stores recordings under `CODEX_HOME/sessions`, defaulting to
`~/.codex/sessions`. Avoid ephemeral sessions. `dx_check_capture` checks one
exact session ID; missing recordings are reported rather than invented.
The shortcut is `$show-dx`, not OpenCode's `/show_dx`.

## Open the report

Results are saved locally, not downloaded:

```text
.dx/<analysis-id>/report.html
.dx/<analysis-id>/analysis.json
```

Open `report.html` in a browser. On Windows, use PowerShell:

```powershell
Invoke-Item -LiteralPath "C:\path\to\project\.dx\<analysis-id>\report.html"
```

If the coding chat fills up, a fresh analysis chat can read the original
session ID or resume a saved analysis ID. It must not analyze its own empty chat.

## Other coding agents

1. Add DX as a local **STDIO MCP server**, using
   [the generic configuration example](examples/mcp-config.json).
2. Complete the task and obtain its **actual saved trajectory**. MCP connectivity
   alone does not give a server access to the host's conversation.
3. Ask the agent to call `dx_prepare_analysis` with the trajectory's path, format
   and annotation-model name. The file must be inside the configured workspace.
4. Apply the returned V2 codebook and submit every chunk through
   `dx_submit_analysis_chunk`. Use `dx_get_analysis` to resume or retrieve the report.

Supported saved formats: normalized JSON, Codex rollout JSONL, OpenCode JSON
exports, recorded Codex app exports, and ATIF v1 JSON.
The host model must support tool calls. Shortcuts and automatic capture are
host-specific; the OpenCode plugin cannot simply be used by another agent.

Optional integrations are retained:
[Freebuff terminal setup](freebuff/README.md) and
[OpenCode configuration](examples/opencode-config.json).
Freebuff has native saved-chat capture tools; its terminal and Desktop cloud
histories are separate. OpenCode uses the plugin in `.opencode/plugins/`;
its local worktree bridge is machine-specific, not installed by cloning this repo.

## Notes

- The demo is inspired by Terminal-Bench, not an exact benchmark reproduction.
- Decisions must be supported by recorded evidence; no count or category mix is forced.
- Model usage remains subject to the connected provider's limits.
- Keep `.dx/` and machine-specific configurations out of Git: they can contain
  private code, transcripts and local paths.
- Source code is in `src/dx_mcp/`; the bundled V2 codebook is `src/dx_mcp/codebook.md`.
