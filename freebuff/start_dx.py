"""Start this checkout's MCP package without installing or invoking a model."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from dx_mcp.server import main

sys.argv = [sys.argv[0], "--workspace", str(root), "--chunk-chars", "8000"]
main()
