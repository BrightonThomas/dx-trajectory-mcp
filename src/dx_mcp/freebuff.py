"""Read Freebuff CLI's persisted chat blocks, never reconstruct a conversation."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from .adapters import analysis_request, normalized, text
from .engine import atomic_json


def freebuff_trajectory(messages: list, session_id: str, model: str = "not recorded") -> dict:
    if not isinstance(messages, list):
        raise ValueError("Freebuff chat-messages.json must contain an array.")
    steps, prompts = [], []

    def append(message: dict, path: list[int], thought="", action="", observation=""):
        if not any((thought, action, observation)):
            return
        step = {"step": len(steps) + 1, "thought": thought, "action": action,
                "observation": observation,
                "source": {"message_id": message.get("id"), "block_path": path}}
        if message.get("timestamp") is not None:
            step["timestamp"] = message["timestamp"]
        steps.append(step)

    def blocks(items: list, message: dict, path: list[int]):
        for index, block in enumerate(items):
            if not isinstance(block, dict):
                raise ValueError("Invalid recorded Freebuff block.")
            location = path + [index]
            kind = block.get("type")
            if kind == "text":
                if block.get("textType") != "reasoning":
                    append(message, location, thought=text(block.get("content")))
            elif kind == "plan":
                append(message, location, thought=text(block.get("content")))
            elif kind == "tool":
                if "input" not in block or not block.get("toolName"):
                    raise ValueError("Recorded tool has no full input or tool name.")
                if str(block["toolName"]).startswith("dx_"):
                    raise ValueError("DX calls appear before the analysis boundary; use a separate task chat.")
                output = block.get("outputRaw")
                if output is None:
                    output = block.get("output")
                if output is None:
                    raise ValueError("A recorded tool has no result yet. Wait for the task to finish.")
                append(message, location, action=block["toolName"] + ": " + text(block["input"]),
                       observation=text(output))
            elif kind == "agent":
                if block.get("status") == "running":
                    raise ValueError("A subagent is still running. Wait for the task to finish.")
                children = block.get("blocks")
                if children:
                    blocks(children, message, location)
                else:
                    raise ValueError("A subagent has no recorded child blocks; its summary is not a full trajectory.")
            elif kind == "ask-user":
                append(message, location, action="ask_user: " + text(block.get("questions")),
                       observation=text(block.get("answers")))
            elif kind == "tool-input":
                raise ValueError("Unfinished tool input in recording; wait for a completed task.")
            elif kind not in {"image", "html", "mode-divider", "agent-list", "sponsored-proposal"}:
                raise ValueError(f"Unsupported Freebuff block {kind!r}; source was not silently omitted.")

    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("Invalid Freebuff message.")
        variant = message.get("variant")
        content = text(message.get("content"))
        if variant == "user":
            # Stop at the first analysis invocation, including a skill-expanded prompt.
            skill_invocation = (content.startswith("I invoke the following skill:")
                                and '<skill name="show-dx">' in content)
            if analysis_request(content) or skill_invocation or "[DX_FREEBUFF_ANALYSIS]" in content:
                break
            if content:
                prompts.append(content)
            continue
        if variant not in {"ai", "agent", "error"}:
            continue
        if message.get("isComplete") is False:
            raise ValueError("Task response is not complete in the saved recording yet.")
        recorded_blocks = message.get("blocks")
        if recorded_blocks:
            blocks(recorded_blocks, message, [])
        elif content:
            if variant == "error":
                append(message, [], observation=content)
            else:
                append(message, [], thought=content)
    result = normalized({"session_id": session_id, "task": "\n\n".join(prompts),
                         "harness": "freebuff-cli", "model": model, "steps": steps})
    if not result["task"]:
        raise ValueError("No task prompt precedes the analysis request in this saved chat.")
    result["adapter_notes"] = [
        "Read Freebuff's saved chat-messages.json, including tool input/outputRaw and nested agent blocks.",
        "Hidden reasoning and non-text UI/advertisement blocks are excluded; no summaries replace tools.",
        "Block order is preserved; parallel subagent blocks do not establish a global execution order.",
    ]
    return result


class FreebuffSessions:
    def __init__(self, workspace: Path):
        self.workspace = workspace.resolve()
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        configured = os.environ.get("DX_FREEBUFF_CHATS_DIR")
        self.root = (Path(configured) if configured else
                     config / "manicode" / "projects" / workspace.name / "chats").resolve()

    def _file(self, chat_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", chat_id) or chat_id in {".", ".."}:
            raise ValueError("Use an exact chat_id returned by dx_list_freebuff_sessions.")
        path = (self.root / chat_id / "chat-messages.json").resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ValueError("No saved Freebuff CLI recording for this chat ID in this project's chat folder.")
        return path

    def _read(self, chat_id: str) -> tuple[Path, bytes, list]:
        path = self._file(chat_id)
        if path.stat().st_size > 80 * 1024 * 1024:
            raise ValueError("Recording exceeds the 80 MB demo limit.")
        raw = path.read_bytes()
        try:
            messages = json.loads(raw)
        except (json.JSONDecodeError, UnicodeError) as error:
            raise ValueError("Recording is not complete JSON yet. Wait for Freebuff to finish saving.") from error
        if not isinstance(messages, list):
            raise ValueError("Expected a saved chat-messages.json array.")
        # Confirm the full project path when Freebuff's accompanying state records it.
        state_path = path.with_name("run-state.json")
        if state_path.is_file():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            recorded_root = state.get("sessionState", {}).get("fileContext", {}).get("projectRoot")
            if recorded_root and Path(recorded_root).resolve() != self.workspace:
                raise ValueError("Freebuff's recorded project root differs from the DX workspace.")
        return path, raw, messages

    def list(self) -> dict:
        sessions = []
        if self.root.is_dir():
            for folder in sorted(self.root.iterdir(), key=lambda p: p.name, reverse=True):
                if not folder.is_dir() or not (folder / "chat-messages.json").is_file():
                    continue
                try:
                    path, _, messages = self._read(folder.name)
                    prompt = next((text(m.get("content")) for m in messages
                                   if isinstance(m, dict) and m.get("variant") == "user"), "")
                    sessions.append({"chat_id": folder.name, "first_prompt_preview": prompt[:220],
                                     "message_count": len(messages), "modified": path.stat().st_mtime})
                except (OSError, ValueError) as error:
                    sessions.append({"chat_id": folder.name, "error": str(error)})
        return {"recording_directory": str(self.root), "sessions": sessions,
                "instruction": "Choose the exact completed task chat, not an unrelated/latest chat. Desktop cloud chats are not CLI recordings."}

    def capture(self, chat_id: str, output: Path) -> dict:
        path, raw, messages = self._read(chat_id)
        trajectory = freebuff_trajectory(messages, chat_id)
        digest = hashlib.sha256(raw).hexdigest()
        snapshot = output / "snapshots" / f"freebuff-{chat_id}-{digest[:12]}.json"
        atomic_json(snapshot, {"session_id": chat_id, "source_path": str(path),
                               "sha256": digest, "chat_messages": messages})
        trajectory["adapter_notes"].extend([f"Original recording: {path}", f"Raw snapshot: {snapshot}",
                                             "Source SHA-256: " + digest])
        return trajectory
