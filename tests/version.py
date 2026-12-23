"""Check the Action's tag and download paths before running a release."""
import argparse
import ast
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def check(root, tag=None):
    program = ast.parse((root / "review.py").read_text())
    version, = [ast.literal_eval(node.value) for node in program.body
                if isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "VERSION"]
    if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", version):
        raise ValueError("Use a three-part release version")
    full = "v" + version
    if tag is not None and tag not in (full, full.split(".")[0]):
        raise ValueError(f"Action tag {tag} does not match CLI {full}")
    readme = (root / "README.md").read_text()
    refs = re.findall(r"uses:\s+123jsen/cloakspec-action@(\S+)", readme)
    if not refs or set(refs) != {full} or f"/releases/tag/{full})" not in readme:
        raise ValueError("README must use the matching Action and CLI")
    archive = f"cloakspec-{version}-x86_64-unknown-linux-gnu-bookworm.tar.gz"
    for name in (".github/workflows/check.yml", "CONTRIBUTING.md"):
        text = (root / name).read_text()
        if f"/releases/download/{full}/{archive}" not in text:
            raise ValueError(f"Outdated binary URL in {name}")
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag")
    args = parser.parse_args()
    tag = args.tag
    if tag is None and os.environ.get("GITHUB_REF_TYPE") == "tag":
        tag = os.environ["GITHUB_REF_NAME"]
    print(check(ROOT, tag))
