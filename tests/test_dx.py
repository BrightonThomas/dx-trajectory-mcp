"""Synthetic checks; no external LLM, session discovery, or thesis data."""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from dx_mcp.adapters import atif, codex, codex_app, normalized, opencode
from dx_mcp.capture import capture_codex, find_codex_log, sessions_directory
from dx_mcp.engine import Engine, fragment_steps


def sample():
    return {"task": "Implement deduplication preserving first occurrence.",
            "harness": "synthetic", "model": "example", "session_id": "test",
            "steps": [{"step": 0, "thought": "I will track seen values in a set.",
                       "action": "seen = set()", "observation": ""}]}


def decision():
    return {"category": "D5", "visibility": "Explicit", "summary": "Track seen values in a set.",
            "evidence": [{"step": 0, "field": "thought", "quote": "track seen values in a set"}]}


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp.name)
        self.engine = Engine(self.workspace, 8000)

    def tearDown(self):
        self.temp.cleanup()

    def test_save_resume_idempotence_and_input_unchanged(self):
        source = self.workspace / "source.json"
        original = json.dumps(sample())
        source.write_text(original, encoding="utf-8")
        pending = self.engine.start_file("source.json", "normalized", "test-extractor")
        self.assertEqual(pending["state"], "annotate_chunk")
        done = self.engine.submit(pending["analysis_id"], 1, [decision()])
        self.assertEqual(done["state"], "complete")
        self.assertEqual(done["decision_count"], 1)
        self.assertEqual(Engine(self.workspace, 8000).get(done["analysis_id"])["state"], "complete")
        self.assertEqual(self.engine.submit(done["analysis_id"], 1, [decision()])["decision_count"], 1)
        self.assertEqual(self.engine.start_file("source.json", "normalized", "test-extractor")["analysis_id"], done["analysis_id"])
        self.assertEqual(source.read_text(encoding="utf-8"), original)
        with self.assertRaises(ValueError):
            self.engine.submit(done["analysis_id"], 1, [])

    def test_validation_does_not_lose_progress(self):
        pending = self.engine.start(sample(), "test")
        for field, value in (("category", "D9"), ("visibility", "Unavailable"), ("category", ["D1", "D2"])):
            item = decision()
            item[field] = value
            result = self.engine.submit(pending["analysis_id"], 1, [item])
            self.assertEqual(result["state"], "validation_error")
            self.assertFalse(result["saved"])
        item = decision()
        item["evidence"][0]["quote"] = "invented evidence"
        result = self.engine.submit(pending["analysis_id"], 1, [item])
        self.assertEqual(result["state"], "validation_error")
        self.assertEqual(self.engine.get(pending["analysis_id"])["chunks_saved"], 0)
        self.assertEqual(self.engine.submit(pending["analysis_id"], 1, [decision()])["state"], "complete")

    def test_multi_chunk_resume_and_no_truncation(self):
        data = sample()
        data["steps"][0]["action"] = "0123456789" * 4000
        chunks = fragment_steps(normalized(data)["steps"], 8000)
        recovered = "".join(f["text"] for group in chunks for f in group if f["field"] == "action")
        self.assertEqual(recovered, data["steps"][0]["action"])
        first = self.engine.start(data, "test")
        self.assertGreater(first["chunk_count"], 1)
        with self.assertRaises(ValueError):
            self.engine.submit(first["analysis_id"], 2, [])
        state = self.engine.submit(first["analysis_id"], 1, [decision()])
        self.assertEqual(state["chunk_number"], 2)
        restarted = Engine(self.workspace, 8000)
        state = restarted.get(first["analysis_id"])
        while state["state"] != "complete":
            state = restarted.submit(first["analysis_id"], state["chunk_number"], [])
        self.assertEqual(state["decision_count"], 1)

    def test_workspace_and_identity(self):
        with self.assertRaises(ValueError):
            self.engine.start_file("../other.json", "normalized", "test")
        with self.assertRaises(ValueError):
            self.engine.get("../escape")
        with self.assertRaises(ValueError):
            self.engine.start({**sample(), "task": ""}, "test")
        with self.assertRaises(ValueError):
            self.engine.start({**sample(), "steps": []}, "test")
        first = self.engine.start(sample(), "one")
        second = self.engine.start(sample(), "two")
        self.assertNotEqual(first["analysis_id"], second["analysis_id"])

    def test_escaping_and_partial_label(self):
        data = sample()
        data["steps"][0]["action"] = '<script>alert("source")</script>'
        state = self.engine.start(data, "test")
        html = Path(state["html_path"]).read_text(encoding="utf-8")
        self.assertIn("Partial", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn("Content-Security-Policy", html)
        self.assertIn('id="step-0"', html)
        self.assertEqual(self.engine.submit(state["analysis_id"], 1, [])["state"], "complete")
        Path(state["html_path"]).unlink()
        self.engine.get(state["analysis_id"])
        self.assertTrue(Path(state["html_path"]).exists())


class AdapterTests(unittest.TestCase):
    def test_explicit_session_directory_is_portable_and_lookup_is_read_only(self):
        session_id = "00000000-0000-4000-8000-000000000003"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "custom-recordings"
            root.mkdir()
            path = root / f"rollout-example-{session_id}.jsonl"
            original = json.dumps({"type": "session_meta", "payload": {"id": session_id}})
            path.write_text(original, encoding="utf-8")
            self.assertEqual(sessions_directory(root), root.resolve())
            self.assertEqual(find_codex_log(session_id, root), path.resolve())
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertEqual(list(root.iterdir()), [path])

    def test_hosted_app_export_preserves_code_and_excludes_linked_dx_turn(self):
        data = {"thread": {"id": "hosted-thread", "hostId": "durable", "model": "test"},
                "page": {"hasMore": False}, "turns": [
                    {"id": "analysis", "startedAt": 2, "items": [
                        {"type": "userMessage", "content": [{"type": "text", "text": "[$show-dx](skill.md)"}]},
                        {"type": "agentMessage", "text": "EXCLUDED ANALYSIS"}]},
                    {"id": "task", "startedAt": 1, "items": [
                        {"type": "userMessage", "content": [{"type": "text", "text": "Merge customers."}]},
                        {"type": "agentMessage", "id": "plan", "text": "I will index records by ID."},
                        {"type": "fileChange", "id": "edit", "changes": [
                            {"path": "merge.py", "diff": {"text": "+records = {}\n", "truncated": False}}]},
                        {"type": "commandExecution", "id": "test", "command": "python check.py",
                         "exitCode": 0, "output": {"text": "PASS", "truncated": False}},
                        {"type": "agentMessage", "text": "Finished; the check passes."}]}]}
        parsed = codex_app(data)
        self.assertEqual(parsed["task"], "Merge customers.")
        self.assertEqual(len(parsed["steps"]), 4)
        self.assertIn("+records = {}", parsed["steps"][1]["action"])
        self.assertEqual(parsed["steps"][2]["observation"], "PASS")
        self.assertNotIn("EXCLUDED", json.dumps(parsed))
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "export.json"
            source.write_text(json.dumps(data), encoding="utf-8")
            engine = Engine(Path(folder))
            with self.assertRaisesRegex(ValueError, "session ID"):
                engine.start_file(str(source), "codex-app", "test", expected_session_id="another-thread")
            self.assertEqual(engine.start_file(str(source), "codex-app", "test",
                                              expected_session_id="hosted-thread")["step_count"], 4)
        data["turns"][1]["items"][3]["output"]["truncated"] = True
        with self.assertRaisesRegex(ValueError, "truncated"):
            codex_app(data)

    def test_atif_retains_message_with_all_tool_arguments_and_original_ids(self):
        patch = {"file_path": "merge.py", "content": "def merge():\n    return {}\n",
                 "old_string": "old", "new_string": "new", "chars": "x", "pattern": "*.json"}
        data = atif({"schema_version": "ATIF-v1.8", "agent": {"name": "codex", "model_name": "test"},
                     "steps": [
                         {"step_id": 1, "source": "user", "message": "Environment context."},
                         {"step_id": 2, "source": "user", "message": "Merge the customer records."},
                         {"step_id": 3, "source": "agent", "message": "I will keep per-field ranks.",
                          "timestamp": "2026-12-20T12:00:00Z", "reasoning_content": "PRIVATE_SCRATCHPAD_SENTINEL",
                          "tool_calls": [{"tool_call_id": "c1", "function_name": "write", "arguments": patch}],
                          "observation": {"results": [{"source_call_id": "c1", "content": "written"}]}}
                     ]})
        step = data["steps"][0]
        self.assertIn("Merge the customer records.", data["task"])
        self.assertEqual(step["step"], 3)
        self.assertEqual(step["thought"], "I will keep per-field ranks.")
        self.assertEqual(json.loads(step["action"])[0]["arguments"], patch)
        self.assertIn("written", step["observation"])
        self.assertEqual(step["timestamp"], "2026-12-20T12:00:00Z")
        self.assertNotIn("PRIVATE_SCRATCHPAD_SENTINEL", json.dumps(data))

    def test_native_capture_retains_code_messages_and_stops_before_dx(self):
        session_id = "00000000-0000-4000-8000-000000000001"
        code = "*** Begin Patch\n*** Add File: merge.py\n+" + "actual code " * 2500 + "\n*** End Patch"
        def message(role, value):
            return {"type": "response_item", "payload": {"type": "message", "role": role,
                    "content": [{"type": "input_text" if role == "user" else "output_text", "text": value}]}}
        records = [
            {"type": "session_meta", "payload": {"id": session_id}},
            {"type": "turn_context", "payload": {"model": "executing-model"}},
            message("user", "Merge customers."), message("assistant", "I will index customers by ID."),
            {"type": "response_item", "timestamp": "2026-12-20T12:00:00Z", "payload": {
                "type": "custom_tool_call", "name": "apply_patch", "call_id": "patch1", "input": code}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "patch1", "output": "Patch saved."}},
            message("assistant", "Finished. The tests pass."),
            message("user", "$show-dx"),
            {"type": "turn_context", "payload": {"model": "analysis-model"}},
            message("assistant", "EXCLUDED DX analysis"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / f"rollout-2026-12-20-{session_id}.jsonl"
            original = "\n".join(json.dumps(r) for r in records) + "\n"
            path.write_text(original, encoding="utf-8")
            result = capture_codex(session_id, root)
            self.assertEqual(len(result["steps"]), 3)
            self.assertEqual(result["steps"][1]["action"], "apply_patch: " + code)
            self.assertEqual(result["steps"][1]["observation"], "Patch saved.")
            self.assertEqual(result["steps"][-1]["thought"], "Finished. The tests pass.")
            self.assertEqual(result["model"], "executing-model")
            self.assertNotIn("EXCLUDED", json.dumps(result))
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            with self.assertRaises(ValueError):
                capture_codex("../other-chat", root)
            with self.assertRaises(ValueError):
                capture_codex("00000000-0000-4000-8000-000000000002", root)

    def test_duplicate_step_ids_rejected(self):
        data = sample()
        data["steps"] *= 2
        with self.assertRaises(ValueError):
            normalized(data)

    def test_opencode_tool_parts_and_analysis_exclusion(self):
        messages = [
            {"info": {"role": "user"}, "parts": [{"type": "text", "text": "Make a test."}]},
            {"info": {"role": "assistant", "modelID": "test"}, "parts": [
                {"type": "text", "text": "I will test an empty input."},
                {"type": "tool", "tool": "bash", "state": {"input": {"command": "test"}, "output": "passed"}}]},
            {"info": {"role": "user"}, "parts": [{"type": "text", "text": "/show_dx"}]},
            {"info": {"role": "assistant"}, "parts": [{"type": "text", "text": "EXCLUDED ANALYSIS"}]},
        ]
        data = opencode({"info": {"id": "ses-example"}, "messages": messages})
        self.assertEqual(len(data["steps"]), 2)
        self.assertEqual(data["steps"][1]["observation"], "passed")
        self.assertNotIn("EXCLUDED", json.dumps(data))

    def test_codex_pairs_calls_without_duplicate_event_messages(self):
        data = codex([
            {"type": "session_meta", "payload": {"id": "saved-test"}},
            {"type": "turn_context", "payload": {"model": "test-model"}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Build a helper."}]}},
            {"type": "response_item", "payload": {"type": "function_call", "call_id": "c1", "name": "exec_command", "arguments": '{"cmd":"test"}'}},
            {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "c1", "output": "passed"}},
            {"type": "event_msg", "payload": {"type": "agent_message", "message": "duplicate"}},
            {"type": "response_item", "payload": {"type": "reasoning", "encrypted_content": "secret"}},
        ])
        self.assertEqual(len(data["steps"]), 1)
        self.assertEqual(data["steps"][0]["observation"], "passed")
        self.assertNotIn("secret", json.dumps(data))
        self.assertEqual(data["model"], "test-model")


class ProtocolTests(unittest.TestCase):
    def test_stdio_handshake_tools_and_synthetic_end_to_end(self):
        async def check(folder):
            params = StdioServerParameters(command=sys.executable,
                                          args=["-m", "dx_mcp", "--workspace", folder],
                                          env=dict(os.environ))
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    initialized = await session.initialize()
                    self.assertIn("DX", initialized.serverInfo.name)
                    self.assertIn("host model", initialized.instructions)
                    tools = await session.list_tools()
                    self.assertEqual(len(tools.tools), 9)
                    self.assertIn("dx_capture_freebuff_session", {t.name for t in tools.tools})
                    self.assertIn("dx_capture_codex_session", {t.name for t in tools.tools})
                    self.assertIn("dx_check_capture", {t.name for t in tools.tools})
                    self.assertIn("dx_start_analysis", {t.name for t in tools.tools})
                    info = await session.call_tool("dx_info", {})
                    self.assertFalse(info.isError)
                    capture_check = await session.call_tool("dx_check_capture", {
                        "session_id": "00000000-0000-4000-8000-000000000099"})
                    self.assertFalse(capture_check.isError)
                    self.assertFalse(json.loads(capture_check.content[0].text)["available"])
                    started = await session.call_tool("dx_prepare_analysis", {
                        "source_path": "example.json", "source_format": "normalized", "extractor_model": "synthetic-test"})
                    self.assertFalse(started.isError)
                    payload = json.loads(started.content[0].text)
                    submitted = await session.call_tool("dx_submit_analysis_chunk", {
                        "analysis_id": payload["analysis_id"], "chunk_number": 1, "decisions": [decision()]})
                    self.assertFalse(submitted.isError)
                    result = json.loads(submitted.content[0].text)
                    self.assertEqual(result["state"], "complete")
                    self.assertTrue(Path(result["html_path"]).is_file())

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "example.json").write_text(json.dumps(sample()), encoding="utf-8")
            async def bounded_check():
                async with asyncio.timeout(25):
                    await check(folder)
            asyncio.run(bounded_check())


if __name__ == "__main__":
    unittest.main()
