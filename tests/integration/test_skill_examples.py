"""Every example shipped in the three project skills runs in the AI image.

No AI is involved: the examples are plain Playwright tests.

- check-cep-vision and sakuli-migration: the working-tree skill is mounted
  read-only over the image's copy, and `npx playwright test` runs in its
  examples/ folder against the local fixture pages (examples/fixture/).
- cep-test-authoring: each worked example runs as a service workspace, with
  the sample app's pages next to the test and a .env holding the demo
  credentials, the way its golden twin runs.

A file under examples/ that is neither run here nor listed in SUPPORT fails
the inventory check, so a new example cannot silently go untested.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import authoring_eval_support as aes
from conftest import CEP_AI_IMAGE, requires_ai_image

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = REPO_ROOT / ".agents" / "skills"
CONTAINER_SKILLS = "/home/pwuser/.agents/skills"

# Playwright examples run in place, per skill.
RUNNABLE = {
    "check-cep-vision": ("basic-click.ts", "hybrid-fallback.ts", "region-scoped.ts", "staged-anchor.ts"),
    "sakuli-migration": ("complete-migration.ts", "cookie-handler.ts", "dom-step.ts",
                         "fallback-step.ts", "image-step.ts"),
}
# Worked authoring examples: folder name -> the pages it needs from the sample app.
AUTHORING_EXAMPLES = {"MultiPageJourney": "journey", "StableVsDynamic": "probes"}
_DEMO_ENV = "DEMO_USER=demo\nDEMO_PASS=Passw0rd!\n"

# Files under examples/ that are not tests themselves: config, helpers,
# capture scripts, fixture pages, templates, docs. Patterns are globs relative
# to the skill's examples/ folder.
SUPPORT = {
    "check-cep-vision": ("playwright.config.ts", "capture-templates.mjs", "fixture/*", "assets/*.png"),
    "sakuli-migration": ("playwright.config.ts", "capture-templates.mjs", "functions/index.ts",
                         "fixture/*", "assets/*.png"),
    "cep-test-authoring": ("README.md", "*/intent.ai", "*/VERIFICATION.md", "*/playwright.config.ts",
                           "*/functions/index.ts"),
}


def _covered(skill):
    covered = set(RUNNABLE.get(skill, ()))
    if skill == "cep-test-authoring":
        covered |= {f"{name}/{name}.test.ts" for name in AUTHORING_EXAMPLES}
    return covered


@pytest.mark.parametrize("skill", sorted(SUPPORT))
def test_every_example_file_is_run_or_support(skill):
    root = SKILLS_DIR / skill / "examples"
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    support = {f for f in files if any(Path(f).match(pattern) for pattern in SUPPORT[skill])}
    unaccounted = sorted(files - support - _covered(skill))
    missing = sorted(_covered(skill) - files)
    assert not unaccounted, f"run these in test_skill_examples.py or list them in SUPPORT: {unaccounted}"
    assert not missing, f"listed as runnable but not present: {missing}"


# --- in-place examples ---------------------------------------------------------

def _run_in_place(skill):
    """Run every example of one skill in the image; {file: passed} from the JSON report."""
    examples = f"{CONTAINER_SKILLS}/{skill}/examples"
    cmd = [
        "podman", "run", "--rm",
        f"--userns=keep-id:uid={aes.CONTAINER_UID},gid={aes.CONTAINER_GID}",
        "--security-opt", "label=disable",
        "--volume", f"{SKILLS_DIR / skill}:{CONTAINER_SKILLS}/{skill}:ro",
        "--entrypoint", "bash",
        CEP_AI_IMAGE,
        "-c", f"cd {examples} && NODE_PATH=/home/pwuser/node_modules "
              "npx playwright test --output /tmp/test-results --reporter=json",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    try:
        report = json.loads(proc.stdout[proc.stdout.index("{"):])
    except ValueError:
        pytest.fail(f"no Playwright JSON report (exit {proc.returncode}):\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
    outcome = {}

    def walk(suite):
        for spec in suite.get("specs", []):
            outcome.setdefault(spec["file"], []).append(spec["ok"])
        for child in suite.get("suites", []):
            walk(child)

    for suite in report.get("suites", []):
        walk(suite)
    return {name: all(oks) for name, oks in outcome.items()}, proc.stdout + proc.stderr


@pytest.fixture(scope="module")
def in_place_results():
    return {skill: _run_in_place(skill) for skill in RUNNABLE}


@requires_ai_image
@pytest.mark.parametrize("skill,example", [(s, e) for s, names in RUNNABLE.items() for e in names],
                         ids=lambda v: v)
def test_example_runs_in_the_image(skill, example, in_place_results):
    outcome, output = in_place_results[skill]
    assert example in outcome, f"{example} produced no test result:\n{output[-2000:]}"
    assert outcome[example], f"{skill}/examples/{example} failed:\n{output[-3000:]}"


# --- worked authoring examples ---------------------------------------------------

@requires_ai_image
@pytest.mark.parametrize("name", sorted(AUTHORING_EXAMPLES))
def test_worked_authoring_example_runs_as_a_workspace(name, tmp_path):
    workspace = tmp_path / name
    shutil.copytree(SKILLS_DIR / "cep-test-authoring" / "examples" / name, workspace)
    pages = AUTHORING_EXAMPLES[name]
    shutil.copytree(aes.SAMPLE_APP / pages, workspace / pages)
    (workspace / ".env").write_text(_DEMO_ENV)

    code, output, steps = aes.run_packaged_test(tmp_path, name)

    assert code == 0, output[-3000:]
    assert aes.perfdata_labels(output, steps) == ["available_balance"]
