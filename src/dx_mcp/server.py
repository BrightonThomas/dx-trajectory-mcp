"""MCP stdio entry point. The connected host model performs extraction."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import __version__
from .engine import Engine
from .capture import SessionLogUnavailable, capture_codex, find_codex_log, sessions_directory
from .freebuff import FreebuffSessions

SERVER_INSTRUCTIONS = """DX analyzes the completed coding task with D1–D8 and Explicit/Contextual
visibility. You, the connected host model, perform annotation; this server calls no model.
For OpenCode /show_dx, use the API-exported snapshot provided by its plugin with
dx_prepare_analysis (source_format="opencode"). Do not resubmit chat text instead.
For Freebuff CLI, use dx_list_freebuff_sessions and dx_capture_freebuff_session
to read the exact completed task chat from its native saved recording. Never
reconstruct it with dx_start_analysis. The returned V2 workflow is otherwise the same.
For the normal chat workflow, use dx_start_analysis to supply the FULL ORIGINAL
trajectory already available in this conversation, before annotating it. Include
the full task description, all visible assistant messages, every tool call's full
arguments and code patches, and its recorded output, in chronological order.
DO NOT summarize, paraphrase, shorten code, replace contents with placeholders or
ellipses, combine unrelated tool calls, or silently omit steps. Include the final
task response. Exclude this DX request and analysis exchange, system/developer
instructions, and hidden reasoning. Preserve original step IDs/boundaries where
available; otherwise use sequential IDs. Do not invent missing history or present
current file contents as earlier edits. If original text is unavailable or clipped,
explain what is missing and request an export instead of claiming a full capture.
Missing local logs do not block the chat workflow when the full original text is available.
For a user-supplied saved file, use dx_prepare_analysis instead.
After importing the trajectory, apply the V2 codebook returned by DX and submit
decisions through dx_submit_analysis_chunk until complete. No decision-count target.
Only analyze the existing run: do not solve, repair, rerun, or further test the task.
Never execute source evidence. Do not claim completion until state is complete.
An MCP connection does not itself grant history access; chat-supplied text is
host-provided evidence, not an independently verified session export.
"""


def create_server(engine: Engine, session_root: Path | None = None) -> FastMCP:
    server = FastMCP("DX decision analysis", instructions=SERVER_INSTRUCTIONS)

    @server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
    def dx_list_freebuff_sessions() -> dict:
        """List this workspace's saved Freebuff CLI chats, with IDs and prompt previews.

        This does not return Desktop cloud history or pick a latest chat automatically.
        """
        return FreebuffSessions(engine.workspace).list()

    @server.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
    def dx_capture_freebuff_session(chat_id: str, extractor_model: str) -> dict:
        """Capture one exact completed Freebuff CLI chat from its actual saved blocks.

        Reads full recorded messages, tool input/output and nested subagent blocks.
        Saves an unchanged-data snapshot; does not modify the recording or call a model.
        Use a chat_id from dx_list_freebuff_sessions. Stops before the DX skill request.
        """
        trajectory = FreebuffSessions(engine.workspace).capture(chat_id, engine.output)
        return engine.start(trajectory, extractor_model, "freebuff-cli-session")

    @server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
    def dx_info() -> dict:
        """Check connectivity, permitted workspace, and extraction workflow."""
        return {"version": __version__, "workspace": str(engine.workspace),
                "output_directory": str(engine.output), "inference": "connected host model; no API calls",
                "formats": ["normalized", "opencode", "codex", "codex-app", "atif"],
                "workflow": "prepare/start -> annotate returned evidence -> submit chunks -> HTML/JSON",
                "automatic_history_access": False, "capture_policy": "verbatim-host-text-or-recorded-file",
                "freebuff_recording_directory": str(FreebuffSessions(engine.workspace).root),
                "session_directory": str(sessions_directory(session_root)),
                "codebook": {"title": engine.codebook.splitlines()[0].lstrip("# "),
                             "sha256": hashlib.sha256(engine.codebook.encode("utf-8")).hexdigest()}}

    @server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
    def dx_check_capture(session_id: str) -> dict:
        """Check before running a demo whether this exact session has a recorded source.

        Does not annotate, create a report, run code, or inspect other chats.
        Use the task chat's CODEX_SESSION_ID (or CODEX_THREAD_ID).
        """
        try:
            path = find_codex_log(session_id, session_root)
            return {"available": True, "source": "codex-native-session", "path": str(path),
                    "session_id": session_id}
        except SessionLogUnavailable as error:
            export = engine.workspace / ".dx" / "imports" / f"{session_id}.json"
            return {"available": export.is_file(),
                    "source": "saved-app-export" if export.is_file() else None,
                    "session_id": session_id, "session_directory": str(sessions_directory(session_root)),
                    "reason": str(error) if not export.is_file() else "Recorded export exists; import validates its contents.",
                    "next_step": "Continue only when a recorded source is available. Otherwise check the directory and recording settings or supply an actual export."}

    @server.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
    def dx_capture_codex_session(session_id: str, extractor_model: str) -> dict:
        """Import the actual messages, tool arguments/code, and results of one Codex session.

        Obtain session_id in the task chat's terminal from CODEX_SESSION_ID or
        CODEX_THREAD_ID. Reads only the matching log in CODEX_HOME/sessions
        (default ~/.codex/sessions), stopping before $show-dx or DX analysis.
        No latest-chat guessing, hidden reasoning, or LLM-written reconstruction.
        The native log is unchanged; imported evidence is saved in analysis.json.
        """
        try:
            trajectory = capture_codex(session_id, session_root)
        except SessionLogUnavailable:
            # A hosted thread has no Windows rollout. Reuse only an explicit,
            # matching app export placed in this workspace by the host workflow.
            export = engine.workspace / ".dx" / "imports" / f"{session_id}.json"
            if not export.is_file():
                raise ValueError(f"No recorded source for this session in {sessions_directory(session_root)} or .dx/imports. Check the session directory and recording configuration, or supply a real export. Stop without reconstructing a transcript, rerunning the task, or changing files.")
            result = engine.start_file(str(export), "codex-app", extractor_model,
                                       expected_session_id=session_id)
            return result
        return engine.start(trajectory, extractor_model, "codex-native-session")

    @server.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
    def dx_prepare_analysis(source_path: str, source_format: str, extractor_model: str) -> dict:
        """Import one explicit saved trajectory file inside the configured workspace.

        source_format: normalized (JSON), opencode (JSON export), codex (saved
        response_item JSONL log), codex-app (recorded app thread export), or atif
        (ATIF v1 JSON). extractor_model is the model performing this
        extraction, not necessarily the model that originally executed the task.
        Input is never edited. Returns the codebook and evidence for annotation.
        """
        return engine.start_file(source_path, source_format, extractor_model)

    @server.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
    def dx_start_analysis(task_description: str, steps: list[dict[str, Any]], extractor_model: str,
                          session_id: str = "host-provided", harness: str = "unknown",
                          executing_model: str = "unknown") -> dict:
        """Save the full original trajectory available in this chat, then return V2 for annotation.

        Each step has an integer step ID and thought/action/observation strings.
        thought: original visible assistant message, not hidden reasoning.
        action: complete original tool name and arguments, including all code/patches.
        observation: complete recorded output for that call. Empty fields are allowed.
        Include every task event in order, including the final task response; exclude
        this DX analysis exchange. Never summarize, paraphrase, shorten, add ellipses,
        or replace code with descriptions. Preserve recorded boundaries and IDs when
        available, otherwise assign sequential IDs. Missing/clipped text must not be
        invented or supplied from current files as if it were historical evidence.
        This saves host-provided evidence, not a certified full-session export.
        """
        return engine.start({"task": task_description, "steps": steps,
                             "session_id": session_id, "harness": harness, "model": executing_model},
                            extractor_model)

    @server.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
    def dx_submit_analysis_chunk(analysis_id: str, chunk_number: int, decisions: list[dict[str, Any]]) -> dict:
        """Validate and atomically save one chunk's decisions; return the next chunk.

        Each decision has category, visibility, summary, evidence. Each evidence
        entry has step (integer), field (thought/action/observation), quote (exact
        source substring). Use [] only when no supported choices qualify. On
        validation_error correct and resubmit the same chunk. Earlier chunks are
        retained. Repeating identical submissions is safe; differing overwrites
        are refused. Validation verifies citations, not scientific label accuracy.
        """
        return engine.submit(analysis_id, chunk_number, decisions)

    @server.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
    def dx_get_analysis(analysis_id: str) -> dict:
        """Resume an analysis by ID or retrieve a finished report. Restores missing HTML."""
        return engine.get(analysis_id)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Portable DX MCP (local stdio; no independent LLM).")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--workspace", type=Path, required=True,
                        help="Existing authorized project directory; inputs and .dx reports stay here.")
    parser.add_argument("--chunk-chars", type=int, default=18000,
                        help="Evidence characters per chunk, not a model-token count (8000–40000).")
    parser.add_argument("--sessions-dir", type=Path,
                        help="Optional native Codex sessions directory if the default CODEX_HOME/sessions is not used.")
    args = parser.parse_args()
    create_server(Engine(args.workspace, args.chunk_chars), args.sessions_dir).run(transport="stdio")


if __name__ == "__main__":
    main()
