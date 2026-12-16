"""The skills shipped in the ai image are exactly the ones git tracks.

The Makefile's PROJECT_SKILLS decides what _copy-skills puts into the image,
the .gitignore allowlist decides what git tracks. A skill in one list but not
the other is either shipped from an untracked folder (missing in a clone) or
tracked but never shipped. Personal skills in .agents/skills/ are in neither.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def makefile_skills():
    match = re.search(r"^PROJECT_SKILLS\s*:=\s*(.+)$", (ROOT / "Makefile").read_text(), re.M)
    assert match, "PROJECT_SKILLS missing in Makefile"
    return set(match.group(1).split())


def gitignore_skills():
    return set(re.findall(r"^!/\.agents/skills/([a-z0-9-]+)/$", (ROOT / ".gitignore").read_text(), re.M))


def tracked_skills():
    out = subprocess.run(["git", "ls-files", ".agents/skills"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return {Path(line).parts[2] for line in out.splitlines()}


def test_makefile_and_gitignore_list_the_same_skills():
    assert makefile_skills() == gitignore_skills()


def test_every_shipped_skill_is_tracked_with_a_skill_md():
    tracked = tracked_skills()
    assert makefile_skills() == tracked
    for name in tracked:
        assert (ROOT / ".agents" / "skills" / name / "SKILL.md").is_file()
