"""Start this checkout's DX package instantly; stdout is reserved for MCP."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1] if "__file__" in globals() else Path.cwd().resolve()
src = root / "src"

# Prefer the local venv that already has `mcp` installed -> instant (<0.2s) start, zero uv lock issues
venv_py = Path(r"D:\Studies\UZH-M.Sc\THESIS\design-decisions-by-LLMs - New\.venv\Scripts\python.exe")
if venv_py.is_file():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(src) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    raise SystemExit(subprocess.call(
        [str(venv_py), "-B", "-u", "-m", "dx_mcp", "--workspace", str(root), *sys.argv[1:]],
        cwd=root,
        env=env,
    ))

# Portable fallback for other machines
uv = shutil.which("uv") or str(Path(sys.executable).parent / "Scripts" / "uv.exe")
raise SystemExit(subprocess.call(
    [uv, "tool", "run", "--from", str(root), "dx-mcp", "--workspace", str(root), *sys.argv[1:]],
    cwd=root,
))
