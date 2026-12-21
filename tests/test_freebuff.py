"""Native-block capture checks; no real chats, models or network requests."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dx_mcp.freebuff import FreebuffSessions, freebuff_trajectory


def recording():
    return [
        {"id": "u1", "variant": "user", "content": "Merge customer records."},
        {"id": "a1", "variant": "ai", "content": "UI fallback", "isComplete": True,
         "blocks": [
             {"type": "text", "content": "I will use a dictionary keyed by ID."},
             {"type": "text", "textType": "reasoning", "content": "PRIVATE_SCRATCHPAD"},
             {"type": "tool", "toolName": "write_file", "toolCallId": "c1",
              "input": {"path": "merge.py", "content": "customers = {}\n" + "# retained\n" * 2500},
              "output": "short UI output", "outputRaw": {"success": True, "detail": "exact raw result"}},
             {"type": "agent", "status": "complete", "agentId": "child", "blocks": [
                 {"type": "tool", "toolName": "run_terminal_command", "toolCallId": "c2",
                  "input": {"command": "python check_result.py"}, "output": "PASS"}]},
             {"type": "text", "content": "Finished the merge and checked the result."}]}]


class FreebuffTests(unittest.TestCase):
    def test_full_code_raw_results_and_nested_tools(self):
        data = freebuff_trajectory(recording(), "chat-1")
        self.assertEqual(len(data["steps"]), 4)
        self.assertIn("# retained\\n" * 2500, data["steps"][1]["action"])
        self.assertIn("exact raw result", data["steps"][1]["observation"])
        self.assertEqual(data["steps"][2]["observation"], "PASS")
        self.assertNotIn("PRIVATE_SCRATCHPAD", json.dumps(data))
        self.assertNotIn("UI fallback", json.dumps(data))

    def test_stops_before_expanded_skill_and_dx_tools(self):
        messages = recording() + [
            {"variant": "user", "content": 'I invoke the following skill:\n<skill name="show-dx">instructions</skill>'},
            {"variant": "ai", "blocks": [{"type": "tool", "toolName": "dx_list_freebuff_sessions", "input": {}, "output": "ANALYSIS"}]}]
        self.assertEqual(len(freebuff_trajectory(messages, "chat-1")["steps"]), 4)

    def test_incomplete_and_unknown_blocks_fail_instead_of_disappearing(self):
        for block in [{"type": "tool-input"}, {"type": "new-unknown-event"},
                      {"type": "agent", "status": "complete", "content": "Only a summary"}]:
            messages = [{"variant": "user", "content": "Task"}, {"variant": "ai", "blocks": [block]}]
            with self.assertRaises(ValueError):
                freebuff_trajectory(messages, "chat-1")

    def test_capture_preserves_source_and_requires_exact_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            chats = root / "chats"
            source = chats / "chat-1" / "chat-messages.json"
            source.parent.mkdir(parents=True)
            original = json.dumps(recording()).encode()
            source.write_bytes(original)
            with patch.dict(os.environ, {"DX_FREEBUFF_CHATS_DIR": str(chats)}):
                reader = FreebuffSessions(root)
                self.assertEqual(reader.list()["sessions"][0]["chat_id"], "chat-1")
                data = reader.capture("chat-1", root / ".dx")
                self.assertEqual(len(data["steps"]), 4)
                self.assertEqual(source.read_bytes(), original)
                snapshot = next((root / ".dx" / "snapshots").glob("*.json"))
                self.assertEqual(json.loads(snapshot.read_text())["chat_messages"], recording())
                with self.assertRaises(ValueError):
                    reader.capture("../chat-1", root / ".dx")


if __name__ == "__main__":
    unittest.main()
