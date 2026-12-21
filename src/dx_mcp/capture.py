"""Read one explicitly identified Codex session, never the latest arbitrary chat."""

import json
import os
from pathlib import Path
from uuid import UUID

from .adapters import codex


class SessionLogUnavailable(ValueError):
    """The configured directory has no native log for the requested session."""


def sessions_directory(session_root: Path | None = None) -> Path:
    codex_home = os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")
    return (session_root if session_root is not None else Path(codex_home) / "sessions").expanduser().resolve()


def find_codex_log(session_id: str, session_root: Path | None = None) -> Path:
    try:
        if str(UUID(session_id)) != session_id.lower():
            raise ValueError
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError("Supply the current Codex session/thread UUID from the task chat.") from error
    root = sessions_directory(session_root)
    matches = [p.resolve() for p in root.rglob(f"*-{session_id}.jsonl") if p.is_file()]
    if not matches:
        raise SessionLogUnavailable(f"No native log for session {session_id} in {root}. Check the session directory or supply a recorded export; missing logs do not establish where execution ran.")
    if len(matches) != 1 or not matches[0].is_relative_to(root):
        raise ValueError("No unique saved log for this session. Supply an explicit saved export; do not reconstruct it from memory.")
    return matches[0]


def capture_codex(session_id: str, session_root: Path | None = None) -> dict:
    path = find_codex_log(session_id, session_root)
    if path.stat().st_size > 80 * 1024 * 1024:
        raise ValueError("Session exceeds 80 MB. Export the relevant task separately.")
    # Read a snapshot. A currently growing final line may not yet be complete.
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    records, incomplete_tail = [], False
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            if index == len(lines) - 1:
                incomplete_tail = True
                break
            raise ValueError(f"Malformed saved-session record at line {index + 1}.")
        if not isinstance(record, dict):
            raise ValueError(f"Invalid saved-session record at line {index + 1}.")
        records.append(record)
    metadata = next((r.get("payload", {}) for r in records if r.get("type") == "session_meta"), {})
    if metadata.get("id") != session_id:
        raise ValueError("Session metadata does not match the requested ID.")
    trajectory = codex(records)
    trajectory["adapter_notes"].append(f"Read directly from the explicitly requested local session: {path}")
    if incomplete_tail:
        trajectory["adapter_notes"].append("An unfinished final log record was not imported; retry if the task's final response is missing.")
    return trajectory
