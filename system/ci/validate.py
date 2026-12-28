"""Hosted CI policy checks. Inputs are environment variables, never shell fragments."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import yaml

# Resolve only from this trusted checkout, never the submitted problem tree.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from contest_config import Manifest

IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]*\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")


class UniqueLoader(yaml.SafeLoader):
    pass


def mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(f"duplicate YAML key: {key!r}")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def validate(root, branch, base, head, base_ref=""):
    if base_ref == "main" and branch.startswith(("problem/", "contest/")):
        raise ValueError("problem and contest branches cannot merge into tooling main")
    if base_ref and branch.startswith("problem/") and not base_ref.startswith("contest/"):
        raise ValueError("problem PRs must target a contest branch")
    if not SHA.fullmatch(base) or not SHA.fullmatch(head):
        raise ValueError("BASE_SHA and HEAD_SHA must be full commit SHAs")
    # Include deletions and both sides of renames by disabling rename detection.
    paths = [p.decode("utf-8") for p in git(
        root, "diff", "--no-renames", "--name-only", "-z", base, head
    ).split(b"\0") if p]
    expected_name = None
    if branch.startswith("problem/"):
        code = branch.removeprefix("problem/")
        if not IDENTIFIER.fullmatch(code):
            raise ValueError("invalid problem branch code")
        forbidden = [p for p in paths if not p.startswith(f"problems/{code}/")]
    elif branch.startswith("contest/"):
        expected_name = branch.removeprefix("contest/")
        if not IDENTIFIER.fullmatch(expected_name):
            raise ValueError("invalid contest branch name")
        forbidden = [p for p in paths if p != "contest.yaml" and not p.startswith(("problems/", "assets/"))]
    else:
        forbidden = [p for p in paths if p == "contest.yaml" or p.startswith(("problems/", "assets/"))]
    if forbidden:
        raise ValueError(f"branch {branch!r} cannot change: {forbidden!r}")

    config_path = root / "contest.yaml"
    if config_path.is_symlink():
        raise ValueError("contest.yaml cannot be a symlink")
    codes = []
    has_manifest = config_path.exists()
    if (expected_name is not None or base_ref.startswith("contest/")) and not has_manifest:
        raise ValueError("contest branches require contest.yaml")
    if has_manifest:
        config = yaml.load(config_path.read_text(), Loader=UniqueLoader)
        if not isinstance(config, dict):
            raise ValueError("contest.yaml must be a mapping")
        name = config.get("name")
        if not isinstance(name, str) or not IDENTIFIER.fullmatch(name):
            raise ValueError("contest name must be a lowercase identifier")
        if expected_name is not None and name != expected_name:
            raise ValueError("contest.yaml name must match contest/<name>")
        manifest_branch = branch if expected_name is not None else (base_ref if base_ref.startswith("contest/") else f"contest/{name}")
        manifest = Manifest(config_path, manifest_branch)
        codes = manifest.problems
        if not isinstance(codes, list) or any(not isinstance(c, str) or not IDENTIFIER.fullmatch(c) for c in codes):
            raise ValueError("problems must be an ordered list of identifier strings")
        if len(set(codes)) != len(codes):
            raise ValueError("contest problems must not contain duplicates")
    problems = root / "problems"
    if problems.is_symlink():
        raise ValueError("problems cannot be a symlink")
    for code in codes:
        problem = problems / code
        if problem.is_symlink() or not problem.is_dir() or not (problem / "problem.yaml").is_file():
            raise ValueError(f"missing problem directory or problem.yaml: {code}")
    available = set()
    if problems.is_dir():
        for problem in problems.iterdir():
            if problem.is_dir():
                if problem.is_symlink() or not IDENTIFIER.fullmatch(problem.name):
                    raise ValueError(f"invalid problem directory: {problem.name!r}")
                available.add(problem.name)
                # These trees are later mounted into Docker on a testing runner.
                if any(p.is_symlink() for p in problem.rglob("*")):
                    raise ValueError(f"problem trees cannot contain symlinks: {problem.name}")
    for code in sorted(available - set(codes)) if has_manifest else []:
        print(f"::warning::Problem {code} is not listed in contest.yaml")
    changed = sorted({p.split("/")[1] for p in paths if p.startswith("problems/") and len(p.split("/")) > 2})
    # Deleted problems have nothing to verify or import.
    changed = [code for code in changed if (problems / code).is_dir()]
    for code in changed:
        if not IDENTIFIER.fullmatch(code) or not (problems / code / "problem.yaml").is_file():
            raise ValueError(f"changed problem lacks problem.yaml: {code!r}")
    return changed


if __name__ == "__main__":
    try:
        root = Path(os.environ["SOURCE_DIR"]).resolve()
        changed = validate(root, os.environ["HEAD_BRANCH"], os.environ["BASE_SHA"], os.environ["HEAD_SHA"], os.environ.get("BASE_REF", ""))
        if output := os.environ.get("GITHUB_OUTPUT"):
            with open(output, "a") as stream:
                stream.write("problems=" + json.dumps(changed, separators=(",", ":")) + "\n")
                stream.write(f"has_problems={'true' if changed else 'false'}\n")
        print("Changed problems:", ", ".join(changed) or "none")
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError, yaml.YAMLError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        sys.exit(1)
