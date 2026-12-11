"""
Build metadata stamped automatically during CI/local packaging so the updater
can detect even single-commit changes on GitHub.
"""
import os
import subprocess
import sys

APP_VERSION = "3.0.2"
BUILD_COMMIT = ""
BUILD_DATE = ""
GITHUB_REPO = "DrXendria/EliteChess"


def get_local_commit() -> str:
    """Return the full or short git SHA of this running build."""
    if BUILD_COMMIT:
        return BUILD_COMMIT.strip()
    try:
        repo_dir = os.path.dirname(os.path.abspath(__file__))
        kwargs = dict(cwd=repo_dir, capture_output=True, text=True, timeout=3)
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc = subprocess.run(["git", "rev-parse", "HEAD"], **kwargs)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception:
        pass
    return ""


def get_short_commit(sha: str = "") -> str:
    val = (sha or get_local_commit()).strip()
    return val[:7] if val else "dev"


def stamp_build_info(commit_sha: str, build_date: str = "") -> None:
    """Update BUILD_COMMIT and BUILD_DATE inside this file prior to PyInstaller bundling."""
    from datetime import datetime, timezone
    import re

    path = os.path.abspath(__file__)
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    sha = (commit_sha or "").strip()
    dt = (build_date or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")).strip()
    text = re.sub(r'^BUILD_COMMIT\s*=\s*".*"$', f'BUILD_COMMIT = "{sha}"', text, flags=re.MULTILINE)
    text = re.sub(r'^BUILD_DATE\s*=\s*".*"$', f'BUILD_DATE = "{dt}"', text, flags=re.MULTILINE)

    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    sha_arg = ""
    if len(sys.argv) >= 3 and sys.argv[1] == "--stamp":
        sha_arg = sys.argv[2]
    else:
        sha_arg = get_local_commit()
    stamp_build_info(sha_arg)
    print(f"Stamped build_info.py: version={APP_VERSION}, commit={sha_arg[:7] if sha_arg else 'unknown'}")
