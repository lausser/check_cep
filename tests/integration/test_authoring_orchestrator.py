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

import json
import os
import signal
import subprocess
import tarfile
import time
from pathlib import Path

import pytest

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


_OPENCODE_STUB = r'''#!/usr/bin/env python3
# Fake `opencode` (spec 034 R13). Critic calls (`--agent`) are counted in
# <tmp>/critic-calls and print the configured output (a list: one entry per
# call, the last repeats). AUTHOR call n stores
# its prompt in <tmp>/author-prompts/<n>.txt and follows plan entry n (the
# last entry repeats): "writes_test", "verification" (VERIFICATION.md text,
# written byte-exact), "append" (added to an existing VERIFICATION.md),
# "stderr" (text written first), "sleep" (s), "then" (stdout line printed
# after the sleep), "sleep_after" (s), "exit".
import glob, json, os, sys, time
TMP = %(tmp)r
cfg = json.load(open(os.path.join(TMP, "stub.json")))
args = sys.argv[1:]
if "--agent" in args:
    with open(os.path.join(TMP, "critic-calls"), "a") as f:
        f.write("1\n")
    open(os.path.join(TMP, "critic-payload.txt"), "w").write(args[-1])
    with open(os.path.join(TMP, "critic-payloads.jsonl"), "a") as f:
        f.write(json.dumps(args[-1]) + "\n")
    output = cfg.get("critic_output")
    if isinstance(output, list):
        call = len(open(os.path.join(TMP, "critic-calls")).readlines())
        output = output[min(call, len(output)) - 1]
    if output is not None:
        print(output)
    sys.stderr.write("critic stderr line\n")
    sys.exit(0)
prompt = args[-1] if args else ""
prompts = os.path.join(TMP, "author-prompts")
open(os.path.join(TMP, "author-env.json"), "w").write(json.dumps(dict(os.environ)))
os.makedirs(prompts, exist_ok=True)
n = len(os.listdir(prompts)) + 1
with open(os.path.join(prompts, "%%d.txt" %% n), "w") as f:
    f.write(prompt)
plans = cfg.get("author") or [{}]
plan = plans[min(n, len(plans)) - 1]
if plan.get("writes_test"):
    name = glob.glob("*.ai")[0][:-3]
    open(name + ".test.ts", "w").write("// test\n")
    open("playwright.config.ts", "w").write("export default {};\n")
if plan.get("verification") is not None:
    with open("VERIFICATION.md", "w", newline="") as f:
        f.write(plan["verification"])
if plan.get("append") is not None:
    with open("VERIFICATION.md", "a", newline="") as f:
        f.write(plan["append"])
if plan.get("stderr"):
    sys.stderr.write(plan["stderr"]); sys.stderr.flush()
time.sleep(plan.get("sleep", 0))
if plan.get("then"):
    print(plan["then"], flush=True)
time.sleep(plan.get("sleep_after", 0))
sys.exit(plan.get("exit", 0))
'''


def _browser_stub(bin_dir, root, **cfg):
    """Fake `cep_browser`: appends its arguments to <root>/browser-calls and,
    per subcommand, prints `<sub>_out` / `<sub>_err` and exits `<sub>_rc`."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    (root / "browser.json").write_text(json.dumps(cfg))
    stub = bin_dir / "cep_browser"
    stub.write_text(f"""#!/usr/bin/env python3
import json, sys
cfg = json.load(open({str(root / "browser.json")!r}))
with open({str(root / "browser-calls")!r}, "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
sub = sys.argv[1]
sys.stdout.write(cfg.get(sub + "_out", ""))
sys.stderr.write(cfg.get(sub + "_err", ""))
sys.exit(cfg.get(sub + "_rc", 0))
""")
    stub.chmod(0o755)
    return str(bin_dir)


def _fakebin(tmp_path, npx_exit=1, critic_output=None, author_writes=False,
             author_plan=None):
    """Create fake `opencode` and `npx` on a bin dir (outside the workspace);
    return the dir path to prepend to PATH. The real `cep_package` is linked
    next to them.

    `opencode` (see _OPENCODE_STUB) follows `author_plan`, a list of per-call
    dicts; `author_writes=True` is short for `[{"writes_test": True}]`. When
    invoked with `--agent critic` it prints `critic_output`, if given.

    `npx` appends its arguments to `<tmp>/npx-args` and exits `npx_exit`; on
    a simulated clean run (npx_exit=0) it also touches VERIFICATION.md in its
    cwd (== $TESTDIR during phase_run), mirroring a real verification pass so
    GATE evaluation can be exercised.
    """
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir(exist_ok=True)
    if author_plan is None:
        author_plan = [{"writes_test": True}] if author_writes else [{}]
    (tmp_path / "stub.json").write_text(json.dumps(
        {"author": author_plan, "critic_output": critic_output}))
    (bin_dir / "opencode").write_text(_OPENCODE_STUB % {"tmp": str(tmp_path)})
    npx_block = "touch VERIFICATION.md\n" if npx_exit == 0 else ""
    (bin_dir / "npx").write_text(
        "#!/bin/sh\n# stubbed `npx playwright test`\n"
        f'echo "$*" >> "{tmp_path}/npx-args"\nenv > "{tmp_path}/npx-env"\n{npx_block}exit {npx_exit}\n'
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
         critic_output=None, author_writes=False, author_plan=None, browser=None):
    env = dict(os.environ)
    # Never leak host AI credentials into the deterministic offline tests.
    for key in ("GEMINI_API_KEY", "OPENCODE_API_KEY", "OPENCODE_MODEL", "CEP_LOCALE", "CEP_TIMEZONE"):
        env.pop(key, None)
    root = Path(intent_path).parents[3]
    env["PATH"] = _browser_stub(root / "browserbin", root, **(browser or {})) + os.pathsep + env["PATH"]
    # Knowledge and results never default to the container paths on the host.
    env.update(_layout_env(Path(intent_path).parents[3]))
    if tmp_path is not None:
        env["PATH"] = (
            _fakebin(tmp_path, npx_exit=npx_exit, critic_output=critic_output,
                     author_writes=author_writes, author_plan=author_plan)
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


def test_verdict_extraction_braces_in_the_prose(tmp_path):
    """Prose that quotes `${balance}` before the JSON and braces after it: the
    span from the first "{" to the last "}" is no JSON, the object is."""
    intent = _workspace(tmp_path)
    critic_output = (
        "The test emits `available_balance=${balance}`.\n"
        '{"verdict": "fail", "findings": [{"severity": "high", "criterion": "x", '
        '"problem": "uses a gloss", "evidence": "`}` in a string"}]}\n'
        "Compare {this}."
    )
    out, code = _run(
        intent,
        args=["-n", "1", "-r", "1"],
        tmp_path=tmp_path,
        npx_exit=0,
        critic_output=critic_output,
    )
    assert "uses a gloss" in out, out
    assert "no readable verdict" not in out, out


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
    path = os.pathsep.join([_model_bin(tmp_path), str(tmp_path / "fakebin"),
                            str(tmp_path / "browserbin"), os.environ["PATH"]])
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


# ---------------------------------------------------------------------------
# Spec 034: deliberate refusal (contracts/refusal.md), SC-003 one-to-one
# ---------------------------------------------------------------------------

REFUSAL = ("CEP-AUTHORING: REFUSED\n\n## Reason\nThe flow contradicts the criteria.\n\n"
           "## Revised intent\nOpen the page and check the heading.\n")
RUN_HEADING = ("The RUN phase of the previous attempt failed: the test did not achieve "
               "N consecutive clean runs, or no test was found.")
CRITIC_HEADING = ("The independent critic rejected the previous attempt. Address these findings "
                  "without weakening any assertion or editing the immutable intent region:")
PACKAGE_HEADING = "Packaging was refused (see cep_package output above); fix and retry."


def _metrics(tmp_path):
    path = tmp_path / "results" / "Portfolio-metrics.json"
    return json.loads(path.read_text()) if path.exists() else None


def _calls(tmp_path, name):
    path = tmp_path / name
    return path.read_text().splitlines() if path.exists() else []


def _prompts(tmp_path):
    folder = tmp_path / "author-prompts"
    if not folder.exists():
        return []
    return [(folder / f"{i}.txt").read_text() for i in range(1, len(list(folder.iterdir())) + 1)]


def _assert_refused(out, code, tmp_path, iteration, cap):
    assert code == 3, out
    metrics = _metrics(tmp_path)
    assert metrics["outcome"] == "refused" and metrics["iterations_used"] == iteration
    progress = (tmp_path / "results" / "Portfolio-progress.md").read_text()
    assert f"- Outcome: REFUSED (iteration {iteration})" in progress
    assert f"- Iterations run: {iteration} / {cap}" in progress
    assert not list((tmp_path / "results").glob("Portfolio-*.tar.gz"))


def _assert_not_refused(out, code, tmp_path):
    assert code != 3, out
    assert "REFUSED — see" not in out
    assert (_metrics(tmp_path) or {}).get("outcome") != "refused"


def test_refusal_own_marker_exit_0(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "3", "-r", "1"], tmp_path=tmp_path, npx_exit=0,
                     critic_output='{"verdict": "pass"}',
                     author_plan=[{"verification": REFUSAL}])
    _assert_refused(out, code, tmp_path, 1, 3)
    assert _calls(tmp_path, "npx-args") == [] and _calls(tmp_path, "critic-calls") == []
    assert (intent.parent / "VERIFICATION.md").read_bytes() == REFUSAL.encode()
    assert f"[iter 1/3] REFUSED — see {intent.parent}/VERIFICATION.md" in out


def test_marker_with_exit_1_and_no_test_is_a_failed_iteration(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": REFUSAL, "exit": 1}])
    _assert_not_refused(out, code, tmp_path)
    assert code == 1 and _metrics(tmp_path)["outcome"] == "cap_reached"
    assert len(_prompts(tmp_path)) == 2


def test_marker_with_exit_1_and_a_test_runs_the_test(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": REFUSAL, "exit": 1, "writes_test": True}])
    _assert_not_refused(out, code, tmp_path)
    assert len(_calls(tmp_path, "npx-args")) == 1


def test_exit_0_without_marker_and_test_is_a_failed_iteration(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path)
    _assert_not_refused(out, code, tmp_path)
    assert code == 1 and len(_calls(tmp_path, "npx-args")) == 1


def test_earlier_iteration_marker_is_not_a_refusal(tmp_path):
    """Iteration 1 writes the refusal line but exits 1; the line is removed
    before iteration 2, which exits 0 without writing one."""
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": REFUSAL, "exit": 1}, {}])
    _assert_not_refused(out, code, tmp_path)
    assert len(_calls(tmp_path, "npx-args")) == 2


def test_earlier_run_marker_with_test_beside_it_runs_the_test(tmp_path):
    for plan in ({}, {"append": "\nmore notes\n"}):      # unchanged file, edited file
        case = tmp_path / ("edited" if plan else "unchanged")
        case.mkdir()
        intent = _workspace(case)
        (intent.parent / "VERIFICATION.md").write_text(REFUSAL)
        (intent.parent / "Portfolio.test.ts").write_text("// test\n")
        out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=case, author_plan=[plan])
        _assert_not_refused(out, code, case)
        assert len(_calls(case, "npx-args")) == 1
        assert ("NOTE: removed the refusal line of an earlier attempt from "
                f"{intent.parent}/VERIFICATION.md") in out
        kept = (intent.parent / "VERIFICATION.md").read_text()
        assert "CEP-AUTHORING: REFUSED" not in kept and "## Revised intent" in kept


def test_new_refusal_after_an_earlier_one_is_recognised(tmp_path):
    """The user revised the intent; the new session refuses again."""
    intent = _workspace(tmp_path)
    (intent.parent / "VERIFICATION.md").write_text(REFUSAL)
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": REFUSAL}])
    _assert_refused(out, code, tmp_path, 1, 2)


@pytest.mark.parametrize("text", [
    "I refused this intent: it cannot be tested.\n",                                # prose
    "The marker CEP-AUTHORING: REFUSED would apply here.\n",                        # in a sentence
    "CEP-AUTHORING: REFUSED because the flow is incoherent\n",                      # longer line
    "`CEP-AUTHORING: REFUSED`\n",                                                   # backticks
    "**CEP-AUTHORING: REFUSED**\n",                                                 # bold
    "- CEP-AUTHORING: REFUSED\n",                                                   # bullet
    "CEP-AUTHORING: REFUSEDr\n",                                                    # trailing r
], ids=["prose", "sentence", "longer-line", "backticks", "bold", "bullet", "trailing-r"])
def test_marker_variants_that_are_not_a_refusal(tmp_path, text):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": text}])
    _assert_not_refused(out, code, tmp_path)
    assert len(_calls(tmp_path, "npx-args")) == 1


def test_verification_missing_is_not_a_refusal(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path)
    _assert_not_refused(out, code, tmp_path)
    assert not (intent.parent / "VERIFICATION.md").exists()


def test_marker_with_surrounding_whitespace_and_cr_is_a_refusal(tmp_path):
    intent = _workspace(tmp_path)
    text = "  CEP-AUTHORING: REFUSED  \r\n\r\n## Reason\r\nr\r\n\r\n## Revised intent\r\ni\r\n"
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": text}])
    _assert_refused(out, code, tmp_path, 1, 2)
    assert "WARNING: refusal incomplete" not in out


def test_unwritable_workspace_never_starts_the_session(tmp_path):
    intent = _workspace(tmp_path)
    intent.parent.chmod(0o555)
    try:
        out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                         author_plan=[{"verification": REFUSAL}])
    finally:
        intent.parent.chmod(0o755)
    assert code == 2, out
    assert _metrics(tmp_path)["outcome"] == "workspace_unwritable"
    assert _prompts(tmp_path) == []


def test_opencode_exit_3_with_marker_and_no_test_is_treated_as_1(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": REFUSAL, "exit": 3}])
    _assert_not_refused(out, code, tmp_path)
    assert code == 1 and "NOTE: opencode exited 3; treated as 1" in out
    assert _metrics(tmp_path)["outcome"] == "cap_reached"


def test_opencode_exit_3_with_marker_and_a_test_runs_the_test(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": REFUSAL, "exit": 3, "writes_test": True}])
    _assert_not_refused(out, code, tmp_path)
    assert len(_calls(tmp_path, "npx-args")) == 1


def test_refusal_in_iteration_2_after_critic_feedback(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "3", "-r", "1"], tmp_path=tmp_path, npx_exit=0,
                     critic_output='{"verdict": "fail"}',
                     author_plan=[{"writes_test": True}, {"verification": REFUSAL}])
    _assert_refused(out, code, tmp_path, 2, 3)
    assert len(_calls(tmp_path, "critic-calls")) == 1


def test_refusal_recognised_again_in_a_new_run(tmp_path):
    """Same workspace, same reason text, second run: recognised again."""
    intent = _workspace(tmp_path)
    for _ in range(2):
        out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                         author_plan=[{"verification": REFUSAL}])
        _assert_refused(out, code, tmp_path, 1, 2)


def test_interrupt_during_author_exits_3_without_metrics(tmp_path):
    intent = _workspace(tmp_path)
    env = dict(os.environ)
    for key in ("GEMINI_API_KEY", "OPENCODE_API_KEY", "OPENCODE_MODEL"):
        env.pop(key, None)
    env.update(_layout_env(tmp_path))
    env["PATH"] = os.pathsep.join([_fakebin(tmp_path, author_plan=[{"sleep": 30}]),
                                   _browser_stub(tmp_path / "browserbin", tmp_path), env["PATH"]])
    proc = subprocess.Popen(["bash", str(CEP_AUTHORING), "-n", "2", str(intent)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True)
    deadline = time.monotonic() + 20
    while not (tmp_path / "author-prompts" / "1.txt").exists():
        assert time.monotonic() < deadline, "AUTHOR never started"
        time.sleep(0.1)
    os.killpg(proc.pid, signal.SIGINT)
    out, err = proc.communicate(timeout=20)
    assert proc.returncode == 3, out + err
    assert "cep_authoring: interrupted" in err
    assert _metrics(tmp_path) is None


# --- refused path side effects (contracts/refusal.md §4) ----------------------

def test_refusal_ignores_a_test_file_and_keeps_everything(tmp_path):
    intent = _workspace(tmp_path)
    results = tmp_path / "results"
    results.mkdir()
    old_pkg = results / "Portfolio-20261201-120000.tar.gz"
    old_pkg.write_bytes(b"earlier package")
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": REFUSAL, "writes_test": True}])
    assert code == 3, out
    test_file = intent.parent / "Portfolio.test.ts"
    assert f"NOTE: ignoring test file {test_file} (refused; not run, not packaged)" in out
    assert test_file.exists() and _calls(tmp_path, "npx-args") == []
    assert old_pkg.read_bytes() == b"earlier package"
    assert sorted(p.name for p in results.glob("*.tar.gz")) == [old_pkg.name]
    hint = f'HINT: copy the "Revised intent" from {intent.parent}/VERIFICATION.md into'
    assert hint in out
    progress = (results / "Portfolio-progress.md").read_text()
    assert hint in progress and f"{intent.parent}/VERIFICATION.md" in progress


@pytest.mark.parametrize("drop,missing", [
    ("reason", "Reason"), ("revised", "Revised intent"), ("both", "Reason, Revised intent")])
def test_incomplete_refusal_warns_and_still_refuses(tmp_path, drop, missing):
    intent = _workspace(tmp_path)
    text = "CEP-AUTHORING: REFUSED\n"
    if drop != "reason" and drop != "both":
        text += "\n## Reason\nr\n"
    if drop != "revised" and drop != "both":
        text += "\n## Revised intent\ni\n"
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path,
                     author_plan=[{"verification": text}])
    _assert_refused(out, code, tmp_path, 1, 2)
    assert f"WARNING: refusal incomplete — missing: {missing}" in out
    progress = (tmp_path / "results" / "Portfolio-progress.md").read_text()
    if "Revised intent" in missing:
        assert "HINT: make the Desired Flow and Success Criteria of" in out
        assert "HINT: make the Desired Flow and Success Criteria of" in progress
    else:
        assert 'HINT: copy the "Revised intent"' in out






# --- feedback headings (contracts/refusal.md §5, FR-013) ----------------------

def _second_prompt(tmp_path, **kw):
    intent = _workspace(tmp_path)
    _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path, **kw)
    prompts = _prompts(tmp_path)
    assert len(prompts) == 2
    return prompts


def test_first_prompt_has_no_feedback_heading(tmp_path):
    first = _second_prompt(tmp_path)[0]
    assert "with exactly this line, without any formatting:\nCEP-AUTHORING: REFUSED\n" in first
    for heading in ("The RUN phase", "The independent critic", "Packaging was refused"):
        assert heading not in first


def test_run_failure_feedback_is_not_a_critic_rejection(tmp_path):
    second = _second_prompt(tmp_path)[1]
    assert RUN_HEADING.replace(" N ", " 1 ") in second
    assert "The independent critic rejected" not in second


def test_critic_failure_feedback_keeps_the_critic_heading(tmp_path):
    second = _second_prompt(tmp_path, npx_exit=0, critic_output='{"verdict": "fail"}')[1]
    assert CRITIC_HEADING in second


def test_packaging_failure_feedback_heading(tmp_path):
    # RUN and critic pass, but no test file exists, so cep_package refuses.
    second = _second_prompt(tmp_path, npx_exit=0, critic_output='{"verdict": "pass"}')[1]
    assert PACKAGE_HEADING in second
    assert "The independent critic rejected" not in second


def test_missing_verification_feedback_names_the_file(tmp_path):
    intent = _workspace(tmp_path)
    # The npx stub touches VERIFICATION.md; a critic that passes sees it gone.
    stub = _fakebin(tmp_path, npx_exit=0)
    Path(stub, "npx").write_text("#!/bin/sh\nexit 0\n")
    skill = tmp_path / "skill" / "references"
    skill.mkdir(parents=True)
    (skill / "critic-prompt.md").write_text("Review the test.\n")
    (tmp_path / "stub.json").write_text(json.dumps(
        {"author": [{"writes_test": True}], "critic_output": '{"verdict": "pass"}'}))
    out, _ = _run(intent, args=["-n", "2", "-r", "1"], env_extra={
        "PATH": os.pathsep.join([stub, _browser_stub(tmp_path / "browserbin", tmp_path), os.environ["PATH"]]),
        "CEP_SKILL_DIR": str(skill.parent)})
    second = _prompts(tmp_path)[1]
    assert "VERIFICATION.md is missing" in second, out
    assert "The independent critic" not in second


# --- the critic's findings (0.35.0) --------------------------------------------

FINDINGS = json.dumps({"verdict": "fail", "findings": [
    {"severity": "high", "criterion": "Success criterion 3",
     "problem": "customer type is changed\nbut not asserted", "evidence": "functions/index.ts:212"},
    {"severity": "low", "problem": "quotes $(touch pwned) and `id`"}]})


def _critic_run(tmp_path, critic_output, n=2):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", str(n), "-r", "1"], tmp_path=tmp_path, npx_exit=0,
                     author_writes=True, critic_output=critic_output)
    return out, code, _prompts(tmp_path), tmp_path / "results" / "Portfolio-critic-unreadable.txt"


@pytest.mark.parametrize("wrap", ["%s", "My review:\n%s\nDone."])
def test_critic_findings_reach_log_and_author(tmp_path, wrap):
    out, code, prompts, raw = _critic_run(tmp_path, wrap % FINDINGS)
    lines = ("- [high] Success criterion 3: customer type is changed but not asserted (functions/index.ts:212)\n"
             "- [low] quotes $(touch pwned) and `id`")
    assert code == 1 and lines in out
    assert CRITIC_HEADING + "\n" + lines in prompts[1]
    assert len(_calls(tmp_path, "critic-calls")) == 2, "a readable verdict is not asked for again"
    assert not raw.exists()


@pytest.mark.parametrize("findings", ["", ', "findings": []', ', "findings": "none"', ', "findings": [null, {}]'])
def test_critic_fail_without_findings_says_so(tmp_path, findings):
    _, code, prompts, _ = _critic_run(tmp_path, '{"verdict": "fail"%s}' % findings)
    assert code == 1 and CRITIC_HEADING in prompts[1]
    assert "The critic named no findings" in prompts[1]


@pytest.mark.parametrize("bad", ["garbage", "", "null", '{"verdict": "maybe"}', '{"verdict": ["pass"]}'])
def test_unreadable_critic_answer_is_asked_for_again(tmp_path, bad):
    out, code, prompts, raw = _critic_run(tmp_path, [bad, '{"verdict": "pass"}'])
    assert code == 0, out
    assert len(prompts) == 1 and len(_calls(tmp_path, "critic-calls")) == 2
    assert _metrics(tmp_path)["model_turns"] == 3
    text = raw.read_text()
    assert bad in text and "critic stderr line" in text and "opencode exited 0" in text
    assert str(raw) in out


def test_two_unreadable_critic_answers_never_pass(tmp_path):
    out, code, prompts, raw = _critic_run(tmp_path, ["bad one", "bad two", "bad three", "bad four"])
    assert code == 1 and "critic verdict='unparseable' — not passing" in out
    assert len(_calls(tmp_path, "critic-calls")) == 4 and len(prompts) == 2
    assert "gave no readable verdict" in prompts[1] and "no findings to work on" in prompts[1]
    assert "critic rejected" not in prompts[1]
    assert all(f"bad {n}" in raw.read_text() for n in ("one", "two", "three", "four"))


def test_critic_requests_differ_after_an_unreadable_answer(tmp_path):
    """A caching gateway repeats its answer to an identical request, so asking
    the same again would return the same unreadable answer, also in the next
    iteration when the author changed nothing."""
    _critic_run(tmp_path, ["bad one", "bad two", "bad three", '{"verdict": "pass"}'])
    payloads = [json.loads(line) for line in _calls(tmp_path, "critic-payloads.jsonl")]
    assert len(payloads) == 4 and len(set(payloads)) == 4
    assert "readable verdict" not in payloads[0]
    for n, payload in enumerate(payloads[1:], 1):
        assert f"Unreadable answers to this request so far: {n}." in payload
        assert payload.rstrip().endswith("Return only the JSON object described above.")


def test_unreadable_answers_of_an_earlier_run_are_removed(tmp_path):
    raw = tmp_path / "results" / "Portfolio-critic-unreadable.txt"
    raw.parent.mkdir()
    raw.write_text("old")
    _critic_run(tmp_path, '{"verdict": "pass"}')
    assert not raw.exists()


# --- exploration tool (spec 034 FR-022, FR-023) --------------------------------

def test_prompt_explores_with_playwright_cli_only(tmp_path):
    first = _second_prompt(tmp_path)[0]
    assert "playwright-cli" in first
    assert "chrome-devtools" not in first.lower()
    assert "--browser" in first and "PLAYWRIGHT_MCP_BROWSER" in first


# ---------------------------------------------------------------------------
# Spec 035: browser language and time zone
# ---------------------------------------------------------------------------

_BROWSER_ENV = {
    "env_out": "export LANG='en_GB.UTF-8'\nexport CEP_LOCALE='en-GB'\nexport CEP_TIMEZONE='Europe/London'\n"
               "unset CEP_HOST_LOCALE CEP_HOST_TIMEZONE\n",
    "env_err": "check_cep: browser language en-GB (intent)\ncheck_cep: browser time zone Europe/London (intent)\n",
    "show_out": "Browser language: en-GB (source: intent)\n",
}


def _browser_calls(tmp_path):
    path = tmp_path / "browser-calls"
    return path.read_text().splitlines() if path.exists() else []


def test_preflight_resolves_the_browser_values(tmp_path):
    intent = _workspace(tmp_path)
    out, _ = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path, browser=_BROWSER_ENV,
                  env_extra={"CEP_HOST_LOCALE": "de-AT"})
    assert _browser_calls(tmp_path)[0] == f"env --intent {intent}"
    assert "check_cep: browser language en-GB (intent)" in out
    env = json.loads((tmp_path / "author-env.json").read_text())
    assert (env["LANG"], env["CEP_LOCALE"], env["CEP_TIMEZONE"]) == ("en_GB.UTF-8", "en-GB", "Europe/London")
    assert "CEP_HOST_LOCALE" not in env


def test_preflight_dry_run_resolves_the_browser_values(tmp_path):
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["--dry-run"], browser=_BROWSER_ENV)
    assert code == 0 and "browser language en-GB" in out
    assert _browser_calls(tmp_path) == [f"env --intent {intent}"]


def test_preflight_invalid_browser_value(tmp_path):
    """Exit 2 before any opencode call (FR-003)."""
    intent = _workspace(tmp_path)
    out, code = _run(intent, tmp_path=tmp_path, browser={
        "env_rc": 2, "env_err": "cep_browser: invalid language 'de_AT' from intent: expected …\n"})
    assert code == 2 and "invalid language 'de_AT' from intent" in out
    assert json.loads((tmp_path / "results" / "Portfolio-metrics.json").read_text())["outcome"] == "preflight_fail"
    assert not (tmp_path / "author-prompts").exists()


def test_preflight_structure_is_checked_before_the_browser(tmp_path):
    intent = _workspace(tmp_path)
    intent.write_text("# Test Intent: X\n")
    assert _run(intent, args=["--dry-run"])[1] == 2
    assert _browser_calls(tmp_path) == []


def test_run_shows_what_a_check_without_overrides_sees(tmp_path):
    intent = _workspace(tmp_path)
    _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path, browser=_BROWSER_ENV, author_writes=True)
    names = {line.split("=", 1)[0] for line in (tmp_path / "npx-env").read_text().splitlines()}
    assert "PATH" in names and not {"CEP_LOCALE", "CEP_TIMEZONE"} & names


def test_critic_gets_the_browser_values(tmp_path):
    intent = _workspace(tmp_path)
    _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path, npx_exit=0, author_writes=True,
         critic_output='{"verdict": "pass"}', browser=_BROWSER_ENV)
    payload = (tmp_path / "critic-payload.txt").read_text()
    assert "=== BROWSER IDENTITY ===\nBrowser language: en-GB (source: intent)\n" in payload


def test_gate_needs_cep_browser_verify(tmp_path):
    """Critic pass + failing verify: no package; the next prompt carries the
    verify output under its own heading."""
    intent = _workspace(tmp_path)
    violation = "playwright.config.ts: project 'chromium' presents no locale, expected 'en-GB' (intent)"
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path, npx_exit=0, author_writes=True,
                     critic_output='{"verdict": "pass"}',
                     browser=dict(_BROWSER_ENV, verify_rc=2, verify_err=violation + "\n"))
    assert code == 1, out
    assert not list((tmp_path / "results").glob("*.tar.gz"))
    assert "GATE: cep_browser verify failed" in out and violation in out
    prompt = (tmp_path / "author-prompts" / "2.txt").read_text()
    assert violation in prompt
    assert "does not carry this session's browser language and time zone" in prompt
    assert "independent critic rejected" not in prompt


def test_verify_findings_reach_the_author_when_the_critic_fails_too(tmp_path):
    """The critic rejects the same tests (point 8); verify names the line to
    write."""
    intent = _workspace(tmp_path)
    violation = "playwright.config.ts: project 'chromium' presents no locale, expected 'en-GB' (intent)"
    out, code = _run(intent, args=["-n", "2", "-r", "1"], tmp_path=tmp_path, npx_exit=0, author_writes=True,
                     critic_output='{"verdict": "fail"}',
                     browser=dict(_BROWSER_ENV, verify_rc=2, verify_err=violation + "\n"))
    assert code == 1, out
    prompt = (tmp_path / "author-prompts" / "2.txt").read_text()
    assert "independent critic rejected" in prompt
    assert "does not carry this session's browser language and time zone" in prompt and violation in prompt


def test_author_prompt_names_the_browser_values(tmp_path):
    intent = _workspace(tmp_path)
    _run(intent, args=["-n", "1"], tmp_path=tmp_path)
    prompt = (tmp_path / "author-prompts" / "1.txt").read_text()
    assert "`cep_browser show`" in prompt and "CEP_LOCALE/CEP_TIMEZONE" in prompt
    assert "only the labels the intent quotes, never their translations" in prompt


# --- a session left waiting for its background jobs ---------------------------

WAITING = "\x1b[90mwaiting for 1 background job\x1b[0m\n"


def test_session_waiting_for_background_jobs_is_stopped(tmp_path):
    """A web server the AI left running kept `opencode run` waiting until the
    harness limit; after the grace period the session is stopped and its turn
    counts as finished."""
    intent = _workspace(tmp_path)
    start = time.monotonic()
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path,
                     env_extra={"CEP_BACKGROUND_GRACE": "2"},
                     author_plan=[{"writes_test": True, "stderr": WAITING, "sleep": 50}])
    assert time.monotonic() - start < 20, out     # SIGINT, not the TERM fallback
    assert "NOTE: the session waited 2s for its background jobs" in out
    assert "[iter 1/1] AUTHOR: opencode exited 0" in out
    assert len(_calls(tmp_path, "npx-args")) == 1     # RUN went on as usual


def test_background_wait_followed_by_output_or_plain_quiet_is_not_stopped(tmp_path):
    """Output after the wait line means the session went on; a quiet session
    without that line is left alone, and its exit code is kept."""
    intent = _workspace(tmp_path)
    out, code = _run(intent, args=["-n", "1", "-r", "1"], tmp_path=tmp_path,
                     env_extra={"CEP_BACKGROUND_GRACE": "4"},
                     author_plan=[{"stderr": WAITING, "sleep": 2, "then": "next step",
                                   "sleep_after": 6, "exit": 5}])
    assert "background jobs" not in out.replace("waiting for 1 background job", "")
    assert "[iter 1/1] AUTHOR: opencode exited 5" in out
