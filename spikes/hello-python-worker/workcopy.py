"""A work copy of this folder, outside the repository.

pywrangler writes two folders beside `pyproject.toml`: `python_modules/`
and `.venv-workers/`. The `.gitignore` of the repository lists neither. So
every run of pywrangler happens in a copy of this folder, and the
repository stays clean.

    uv run python workcopy.py <new folder outside the repository>
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

WORKER_DIR = Path(__file__).resolve().parent

# The folders that the tools make. A work copy gets its own.
TOOL_FOLDERS = (
    ".venv",
    ".venv-workers",
    "node_modules",
    "python_modules",
    ".wrangler",
    "__pycache__",
)

# The secret files that the `.gitignore` of the repository names. The Worker
# reads no secret, so this folder holds none. If one appears here, it must
# not leave the repository in a copy.
SECRET_FILES = (
    ".env",
    ".env.*",
    ".envrc",
    ".dev.vars",
    ".dev.vars.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "secrets.json",
)

# The tools of a work copy, each from its tracked lock file: the Python
# tools, wrangler, and the libraries that pywrangler bundles.
INSTALL_COMMANDS = (
    ("uv", "sync", "--locked"),
    ("npm", "ci", "--no-fund", "--no-audit"),
    ("uv", "run", "pywrangler", "sync"),
)


def tool_env() -> dict[str, str]:
    """Give the environment for a tool that runs in a work copy."""
    # `VIRTUAL_ENV` of a caller would point uv at the wrong environment.
    env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    env["WRANGLER_SEND_METRICS"] = "false"
    return env


def _repository_root(start: Path) -> Path | None:
    for folder in (start, *start.parents):
        if (folder / ".git").exists():
            return folder
    return None


def make_work_copy(target: Path) -> Path:
    """Copy this folder to `target` and install its tools there.

    `target` must not exist, and it must be outside the repository. When an
    install step fails, the half-made copy is removed again.
    """
    target = target.resolve()
    root = _repository_root(WORKER_DIR)
    if root is not None and target.is_relative_to(root):
        raise ValueError(f"the work copy must be outside the repository: {target}")
    left_out = shutil.ignore_patterns(*TOOL_FOLDERS, *SECRET_FILES)
    shutil.copytree(WORKER_DIR, target, ignore=left_out)
    try:
        for command in INSTALL_COMMANDS:
            subprocess.run(command, cwd=target, env=tool_env(), check=True)
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(make_work_copy(Path(sys.argv[1])))
