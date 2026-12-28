"""Testing runner entry point; only trusted main code runs on the host."""
import os
from pathlib import Path
import subprocess

from validate import IDENTIFIER

branch = os.environ["HEAD_BRANCH"]
if not branch.startswith("problem/"):
    raise ValueError("only problem branches can deploy to testing")
code = branch.removeprefix("problem/")
if not IDENTIFIER.fullmatch(code):
    raise ValueError("invalid problem code")
root = Path(os.environ["SOURCE_DIR"]).resolve()
problem = root / "problems" / code
if problem.is_symlink() or not problem.is_dir():
    raise ValueError("problem directory is missing or is a symlink")
script = Path(__file__).resolve().parents[1] / "scripts" / "import_problem.sh"
subprocess.run(["bash", str(script), str(problem)], check=True)
