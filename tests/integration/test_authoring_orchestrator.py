"""Unit-style tests for the cep_authoring orchestrator (spec 020, US4) and
cep_package, in the service-workspace layout (spec 030).

These exercise the parts that need no real AI or browser:
  - PREFLIGHT failures (missing required section, missing @-referenced file,
    a `google/…` model without GEMINI_API_KEY, an explicit OPENCODE_MODEL
    that does not resolve) each exit 2 with a message naming the problem;
    the metrics record carries the resolved reasoning effort.
  - Cap-termination: when the loop never passes the gate, it produces no
    package, writes a progress report to the results dir, and exits 1.
  - Critic verdict extraction (contract §3): clean JSON, JSON embedded in
    prose, and unparseable output each drive the correct GATE outcome.
  - Layout (spec 030): the intent folder is the workspace and the test
    folder; knowledge comes from $CEP_KNOWLEDGE_FILE; progress, metrics and
    the package land in $CEP_RESULTS_DIR; Playwright output goes to the
    scratch area.

`opencode` and `npx` are stubbed on PATH so the loop runs without the real
tools. Unless a case configures otherwise, RUN is stubbed to always fail, so
the gate is never reached and the cap path is exercised deterministically.
The default free model (`opencode/big-pickle`) is keyless, so no credential
env var is needed to pass PREFLIGHT.
"""

import os
import subprocess
import tarfile
from pathlib import Path

IMAGE_DIR = Path(__file__).parent.parent.parent / "src" / "container" / "image"
CEP_AUTHORING = IMAGE_DIR / "cep_authoring"
CEP_PACKAGE = IMAGE_DIR / "cep_package"

_INTENT_TEMPLATE = """# Test Intent: {name}

Site: demo

## Target URL

https://example.com

## Desired Flow

I opened the page and saw the heading.

## Success Criteria

The heading is visible.

## Lessons Learned
"""


def _workspace(tmp_path, name="Portfolio"):
    """A service workspace `<tmp>/tests/demo/<name>/` holding one intent
    file; returns the intent path."""
    ws = tmp_path / "tests" / "demo" / name
    ws.mkdir(parents=True)
    intent = ws / f"{name}.ai"
    intent.write_text(_INTENT_TEMPLATE.format(name=name))
    return intent


def _fakebin(tmp_path, npx_exit=1, critic_output=None, author_writes=False):
    """Create fake `opencode` and `npx` on a bin dir (outside the workspace);
    return the dir path to prepend to PATH. The real `cep_package` is linked
    next to them.

    `opencode` no-ops (exit 0) for AUTHOR calls; with `author_writes` it
    writes `<Name>.test.ts` and `playwright.config.ts` into its cwd (the
    workspace). When invoked with `--agent critic` it prints `critic_output`
    verbatim to stdout, if given.

    `npx` appends its arguments to `<tmp>/npx-args` and exits `npx_exit`; on
    a simulated clean run (npx_exit=0) it also touches VERIFICATION.md in its
    cwd (== $TESTDIR during phase_run), mirroring a real verification pass so
    GATE evaluation can be exercised.
    """
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir(exist_ok=True)
    critic_block = ""
    if critic_output is not None:
        critic_block = f"""
is_critic=0
for a in "$@"; do
  [ "$a" = "--agent" ] && is_critic=1
done
if [ "$is_critic" = "1" ]; then
  cat <<'CRITIC_OUTPUT_EOF'
{critic_output}
CRITIC_OUTPUT_EOF
  exit 0
fi
"""
    author_block = ""
    if author_writes:
        author_block = (
            'for f in *.ai; do n="${f%.ai}"; done\n'
            'echo "// test" > "$n.test.ts"\n'
            'echo "export default {};" > playwright.config.ts\n'
        )
    (bin_dir / "opencode").write_text(f"#!/bin/sh\n{critic_block}{author_block}exit 0\n")
    npx_block = "touch VERIFICATION.md\n" if npx_exit == 0 else ""
    (bin_dir / "npx").write_text(
        "#!/bin/sh\n# stubbed `npx playwright test`\n"
        f'echo "$*" >> "{tmp_path}/npx-args"\n{npx_block}exit {npx_exit}\n'
    )
    for name in ("opencode", "npx"):
        (bin_dir / name).chmod(0o755)
    if not (bin_dir / "cep_package").exists():
        (bin_dir / "cep_package").symlink_to(CEP_PACKAGE)
    return str(bin_dir)


def _layout_env(root, knowledge_text=None):
    """Knowledge file and results dir outside the workspace (spec 030)."""
    knowledge = root / "knowledge" / "KNOWLEDGE.md"
    knowledge.parent.mkdir(exist_ok=True)
    if knowledge_text is not None or not knowledge.exists():
        knowledge.write_text(knowledge_text or "")
    return {"CEP_KNOWLEDGE_FILE": str(knowledge),
            "CEP_RESULTS_DIR": str(root / "results")}


def _run(intent_path, args=None, env_extra=None, tmp_path=None, npx_exit=1,
         critic_output=None, author_writes=False):
    env = dict(os.environ)
    # Never leak host AI credentials into the deterministic offline tests.
    for key in ("GEMINI_API_KEY", "OPENCODE_API_KEY", "OPENCODE_MODEL"):
        env.pop(key, None)
    # Knowledge and results never default to the container paths on the host.
    env.update(_layout_env(Path(intent_path).parents[3]))
    if tmp_path is not None:
        env["PATH"] = (
            _fakebin(tmp_path, npx_exit=npx_exit, critic_output=critic_output,
                     author_writes=author_writes)
            + os.pathsep
            + env["PATH"]
        )
    if critic_output is not None:
        # phase_critic bails out before invoking opencode if the (real,
        # container-only) critic prompt file is absent — provide a stub so
        # CRITIC is actually reached in these host-side tests.
        skill_dir = tmp_path / "fake-skill"
        (skill_dir / "references").mkdir(parents=True, exist_ok=True)
        (skill_dir / "references" / "critic-prompt.md").write_text("Review the test.\n")
        env["CEP_SKILL_DIR"] = str(skill_dir)
    if env_extra:
        env.update(env_extra)
    cmd = ["bash", str(CEP_AUTHORING)] + (args or []) + [str(intent_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
    return proc.stdout + proc.stderr, proc.returncode


def test_preflight_missing_section(tmp_path):
    intent = _workspace(tmp_path)
    text = _INTENT_TEMPLATE.format(name="Portfolio").replace(
        "## Success Criteria\n\nThe heading is visible.\n\n", ""
    )
    intent.write_text(text)
    out, code = _run(intent, args=["--dry-run"])
    assert code == 2, out
    assert "## Success Criteria" in out
    assert "missing required section" in out


def test_preflight_missing_referenced_file(tmp_path):
    intent = _workspace(tmp_path)
    text = _INTENT_TEMPLATE.format(name="Portfolio").replace(
        "## Element Hints", ""
    )
    # add a reference to a file that does not exist
    text = text.replace(
        "I opened the page and saw the heading.",
        "I clicked the button that looks like @login-button.png.",
    )
    intent.write_text(text)
    out, code = _run(intent, args=["--dry-run"])
    assert code == 2, out
    assert "@login-button.png" in out
    assert "referenced file not found" in out


def test_preflight_google_model_without_key_fails(tmp_path):
    """A `google/…` OPENCODE_MODEL without GEMINI_API_KEY fails PREFLIGHT
    with exit 2 (contract §1) — the only credential check left."""
    intent = _workspace(tmp_path)
    out, code = _run(
        intent,
        args=["--dry-run"],
        env_extra={"OPENCODE_MODEL": "google/gemini-3.1-flash-lite"},
    )
    assert code == 2, out
    assert "GEMINI_API_KEY" in out


def test_dry_run_passes_on_valid_intent(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["--dry-run"])
    assert code == 0, out
    assert "DRY-RUN" in out


def test_cap_termination_no_package(tmp_path):
    """RUN always fails → gate never passes → cap reached → exit 1, a progress
    report is written, and no package is produced."""
    intent = _workspace(tmp_path)
    out, code = _run(
        intent,
        args=["-n", "2", "-r", "2"],
        tmp_path=tmp_path,
    )
    assert code == 1, out
    # progress report and metrics in the results dir, no package tarball
    results = tmp_path / "results"
    assert (results / "Portfolio-progress.md").exists(), out
    assert (results / "Portfolio-metrics.json").exists(), out
    assert not list(tmp_path.rglob("*.tar.gz")), "no package should be produced at the cap"
    assert "cap of 2 iterations reached" in out
    ws = intent.parent
    assert sorted(p.name for p in ws.iterdir()) == ["Portfolio.ai"], \
        "nothing but the intent may remain in the workspace"
    # every verification run keeps its output in the scratch area
    args = (tmp_path / "npx-args").read_text().splitlines()
    assert args and all("--output /home/pwuser/scratch/test-results" in a for a in args)


def test_verdict_extraction_clean_json(tmp_path):
    """A critic stdout that is exactly a JSON object parses via the
    whole-stdout JSON.parse path and gates as pass."""
    intent = _workspace(tmp_path)
    out, code = _run(
        intent,
        args=["-n", "1", "-r", "1"],
        tmp_path=tmp_path,
        npx_exit=0,
        critic_output='{"verdict": "pass", "findings": []}',
    )
    assert "GATE: pass" in out, out


def test_verdict_extraction_json_in_prose(tmp_path):
    """A critic stdout with the JSON object embedded in surrounding prose
    falls back to the last-{…}-block regex and still gates as pass."""
    intent = _workspace(tmp_path)
    critic_output = (
        "Here is my review of the authored test.\n"
        '{"verdict": "pass", "findings": '
        '[{"severity": "low", "criterion": "style", "problem": "minor", "evidence": "n/a"}]}\n'
        "Let me know if you have questions."
    )
    out, code = _run(
        intent,
        args=["-n", "1", "-r", "1"],
        tmp_path=tmp_path,
        npx_exit=0,
        critic_output=critic_output,
    )
    assert "GATE: pass" in out, out


def test_verdict_extraction_garbage(tmp_path):
    """Unparseable critic stdout extracts an empty verdict, which gates as
    fail (conservative default — never a silent pass)."""
    intent = _workspace(tmp_path)
    out, code = _run(
        intent,
        args=["-n", "1", "-r", "1"],
        tmp_path=tmp_path,
        npx_exit=0,
        critic_output="not json at all, just garbage output",
    )
    assert "GATE: pass" not in out, out
    assert "not passing" in out, out


# ---------------------------------------------------------------------------
# Spec 030: full PACKAGE path in the service layout
# ---------------------------------------------------------------------------

def test_package_path_service_layout(tmp_path):
    """AUTHOR writes at the workspace root, RUN and CRITIC pass, PACKAGE puts
    the archive into the results dir; the workspace keeps only the allowed
    content and no KNOWLEDGE.md (FR-012, FR-019, FR-023)."""
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path,
                     npx_exit=0, critic_output='{"verdict": "pass"}',
                     author_writes=True)
    assert code == 0, out
    ws = intent.parent
    assert sorted(p.name for p in ws.iterdir()) == [
        "Portfolio.ai", "Portfolio.test.ts", "VERIFICATION.md", "playwright.config.ts"]
    archives = list((tmp_path / "results").glob("Portfolio-*.tar.gz"))
    assert len(archives) == 1, out
    assert (tmp_path / "results" / "Portfolio-metrics.json").exists()
    with tarfile.open(str(archives[0])) as tar:
        names = set(tar.getnames())
    assert {"Portfolio/Portfolio.ai", "Portfolio/Portfolio.test.ts",
            "Portfolio/KNOWLEDGE.md"} <= names


def test_reentry_keeps_existing_files(tmp_path):
    """A second session on an existing workspace starts from its files: the
    intent (with Lessons Learned), test, config and assets stay as they are,
    and no second *.ai appears (US2)."""
    intent = _workspace(tmp_path)
    ws = intent.parent
    intent.write_text(intent.read_text() + "- the cookie banner needs a click\n")
    (ws / "Portfolio.test.ts").write_text("// existing test\n")
    (ws / "playwright.config.ts").write_text("export default {};\n")
    (ws / "assets").mkdir()
    (ws / "assets" / "x.png").write_bytes(b"\x89PNG")
    before = {p: p.read_bytes() for p in ws.rglob("*") if p.is_file()}
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path)
    assert code == 1, out
    after = {p: p.read_bytes() for p in ws.rglob("*") if p.is_file()}
    assert after == before
    assert [p.name for p in ws.glob("*.ai")] == ["Portfolio.ai"]


def test_knowledge_from_env_file(tmp_path):
    """PREFLIGHT reads $CEP_KNOWLEDGE_FILE; nothing writes KNOWLEDGE.md into
    the workspace (FR-015, FR-019)."""
    intent = _workspace(tmp_path)
    _layout_env(tmp_path, knowledge_text="- login is slow\n")
    out, code = _run(intent, args=["--dry-run"])
    assert code == 0, out
    assert f"site knowledge found: {tmp_path}/knowledge/KNOWLEDGE.md" in out
    assert not (intent.parent / "KNOWLEDGE.md").exists()


# ---------------------------------------------------------------------------
# cep_package [<dir>] (spec 030, contracts/authoring-tools.md)
# ---------------------------------------------------------------------------

def _package_ws(tmp_path, name="Login", test="Login.test.ts", intents=("Login.ai",)):
    ws = tmp_path / "tests" / "demo" / name
    ws.mkdir(parents=True)
    for i in intents:
        (ws / i).write_text(_INTENT_TEMPLATE.format(name=name))
    if test:
        (ws / test).write_text("// t\n")
    (ws / "playwright.config.ts").write_text("export default {};\n")
    (ws / "VERIFICATION.md").write_text("ok\n")
    return ws


def _package(ws, tmp_path, cwd=None, knowledge_text=None, args=None):
    env = dict(os.environ)
    env.update(_layout_env(tmp_path, knowledge_text=knowledge_text))
    cmd = ["bash", str(CEP_PACKAGE)] + ([str(ws)] if args is None else args)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                          env=env, cwd=str(cwd or tmp_path))
    return proc.stdout + proc.stderr, proc.returncode


def test_package_no_intent_exit_2(tmp_path):
    ws = _package_ws(tmp_path, intents=())
    out, code = _package(ws, tmp_path)
    assert code == 2, out
    assert "exactly one *.ai" in out


def test_package_two_intents_exit_2(tmp_path):
    ws = _package_ws(tmp_path, intents=("Login.ai", "Other.ai"))
    out, code = _package(ws, tmp_path)
    assert code == 2, out
    assert "found 2" in out


def test_package_spec_only_accepted_and_default_dir(tmp_path):
    """A *.spec.ts-only folder is accepted; without an argument the current
    directory is packaged; the archive's top folder is <Name>/ and holds an
    (empty) knowledge snapshot."""
    ws = _package_ws(tmp_path, test="login.spec.ts")
    out, code = _package(ws, tmp_path, cwd=ws, args=[])
    assert code == 0, out
    archives = list((tmp_path / "results").glob("Login-*.tar.gz"))
    assert len(archives) == 1, out
    with tarfile.open(str(archives[0])) as tar:
        names = tar.getnames()
        snapshot = tar.extractfile("Login/KNOWLEDGE.md").read()
    assert all(n == "Login" or n.startswith("Login/") for n in names)
    assert "Login/login.spec.ts" in names
    assert snapshot == b""
    assert not list(ws.glob("*.tar.gz"))


def test_package_missing_test_exit_2(tmp_path):
    ws = _package_ws(tmp_path, test=None)
    out, code = _package(ws, tmp_path)
    assert code == 2, out
    assert "missing the Playwright test" in out


def test_package_name_with_spaces(tmp_path):
    ws = _package_ws(tmp_path, name="My Login", test="My Login.test.ts",
                     intents=("My Login.ai",))
    out, code = _package(ws, tmp_path, knowledge_text="- k\n")
    assert code == 0, out
    archives = list((tmp_path / "results").glob("My Login-*.tar.gz"))
    assert len(archives) == 1, out
    with tarfile.open(str(archives[0])) as tar:
        assert tar.extractfile("My Login/KNOWLEDGE.md").read() == b"- k\n"


def test_package_cleartext_password_warns_without_printing_it(tmp_path):
    """A cleartext password is the author's decision: the archive is built,
    the warning names file and line but never the value."""
    ws = _package_ws(tmp_path)
    (ws / "Login.test.ts").write_text("// t\nconst password = 'hunter2';\n")
    out, code = _package(ws, tmp_path)
    assert code == 0, out
    assert "WARNING: CLEARTEXT PASSWORD? Login/Login.test.ts line 2" in out
    assert "hunter2" not in out
    assert len(list((tmp_path / "results").glob("Login-*.tar.gz"))) == 1, out


# --- explicit OPENCODE_MODEL must resolve (spec 033, cep-model contract) ------

_MODELS = "in-house/bench-model\nopencode/big-pickle\n"
_DEBUG_CONFIG = ('[{"type":"document","info":{"providers":{"in-house":{"models":{"bench-model":'
                 '{"name":"bench-model","settings":{"reasoningEffort":"high"}}}}}}}]')


def _model_bin(tmp_path):
    """`opencode models|debug` answered from fixtures, everything else passed
    on to the loop stub in fakebin; the real cep_model next to it."""
    bin_dir = tmp_path / "modelbin"
    bin_dir.mkdir(exist_ok=True)
    (tmp_path / "models.txt").write_text(_MODELS)
    (tmp_path / "debug.json").write_text(_DEBUG_CONFIG)
    (bin_dir / "opencode").write_text(
        "#!/bin/sh\n"
        f'case "$1" in models) cat "{tmp_path}/models.txt"; exit 0 ;; '
        f'debug) cat "{tmp_path}/debug.json"; exit 0 ;; esac\n'
        f'exec "{tmp_path}/fakebin/opencode" "$@"\n')
    (bin_dir / "opencode").chmod(0o755)
    (bin_dir / "cep_model").symlink_to(IMAGE_DIR / "cep_model")
    return str(bin_dir)


def _run_with_model(tmp_path, model, args):
    intent = _workspace(tmp_path)
    _fakebin(tmp_path)
    path = os.pathsep.join([_model_bin(tmp_path), str(tmp_path / "fakebin"), os.environ["PATH"]])
    env = {"PATH": path, "OPENCODE_MODEL": model}
    return _run(intent, args=args, env_extra=env), tmp_path / "results" / "Portfolio-metrics.json"


def test_preflight_unknown_model_fails(tmp_path):
    (out, code), metrics = _run_with_model(tmp_path, "in-house/nosuch", ["--dry-run"])
    assert code == 2, out
    assert ("cep_model: model 'in-house/nosuch' does not resolve; "
            "available providers: in-house, opencode") in out
    assert '"effort": "unset"' in metrics.read_text()


def test_preflight_unknown_variant_fails(tmp_path):
    (out, code), _ = _run_with_model(tmp_path, "in-house/bench-model#nope", ["--dry-run"])
    assert code == 2, out
    assert "has no variant 'nope'" in out


def test_preflight_known_model_records_effort(tmp_path):
    (out, code), metrics = _run_with_model(tmp_path, "in-house/bench-model", ["-n", "1", "-r", "1"])
    assert "PREFLIGHT: model=in-house/bench-model effort=high" in out
    assert code == 1, out  # stubbed RUN always fails → cap
    record = metrics.read_text()
    assert '"model": "in-house/bench-model"' in record and '"effort": "high"' in record


def test_preflight_without_model_records_effort_unset(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path)
    assert code == 1, out
    record = (tmp_path / "results" / "Portfolio-metrics.json").read_text()
    assert '"model": "opencode/big-pickle"' in record and '"effort": "unset"' in record
