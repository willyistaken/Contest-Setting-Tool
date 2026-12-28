"""Call trusted verification scripts with argument arrays, never shell interpolation."""
import json
import os
from pathlib import Path
import subprocess

from validate import IDENTIFIER

root = Path(os.environ["SOURCE_DIR"]).resolve()
script = Path(__file__).resolve().parents[1] / "scripts" / "check_problem.sh"
codes = json.loads(os.environ["CHANGED_PROBLEMS"])
if not isinstance(codes, list) or any(not isinstance(c, str) or not IDENTIFIER.fullmatch(c) for c in codes):
    raise ValueError("invalid changed problem list")
for code in codes:
    subprocess.run(["bash", str(script), str(root / "problems" / code)], check=True)
