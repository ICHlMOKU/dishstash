"""Only what belongs to Dishstash is in its repository: files left behind by a test or a download were twice."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOP = {".github", ".gitignore", "CHANGELOG.md", "Dockerfile", "LICENSE.md", "README.md", "app", "docker", "docker-compose.yml", "docs", "icon.png", "server",
       "unraid", "wiki"}
STRAY = {".whl", ".pyc", ".log", ".db", ".apk", ".zip", ".paprikarecipes", ".mp3", ".mp4", ".part", ".tmp"}


def test_nothing_was_left_behind():
    try:
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a copy of the repository")
    if not files:
        pytest.skip("not a copy of the repository")
    assert {name.split("/")[0] for name in files} <= TOP
    assert not [name for name in files if Path(name).suffix.lower() in STRAY]


def test_the_guide_and_the_front_page_were_gone_through_for_this_version():
    script = ROOT / ".github" / "scripts" / "release-check.sh"
    if not script.exists():
        pytest.skip("not a copy of the repository")
    done = subprocess.run(["bash", str(script)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
