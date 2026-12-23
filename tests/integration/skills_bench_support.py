"""Support for the spec-033 skills benchmark (contracts/benchmark.md).

A frozen set of authoring tasks (tests/authoring-eval/tasks/<Task>/task.json)
is run 3x on the 0.32.0 skills ("before") and 3x on the revised skills
("after"), in the SAME AI image, with one fixed model at reasoning effort
high. Only the skills differ: they are mounted read-only over the image's
copies. Every task run is scored by the harness from artifacts (S1-S5,
research R5); nothing is read from cep_authoring log lines.

Reuses the spec-021 eval helpers in authoring_eval_support.py. Nothing here
runs unless the caller passed the CEP_AI_EVAL=1 + CEP_BENCH_RUN gate; the
module has no import-time side effects.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Optional

import authoring_eval_support as aes
from authoring_eval_support import EvalCase, RunResult

REPO_ROOT = Path(__file__).resolve().parents[2]
TASKS_DIR = REPO_ROOT / "tests" / "authoring-eval" / "tasks"
RESULTS_DIR = REPO_ROOT / "maintainer" / "benchmarks" / "authoring"
JUDGE_DIR = TASKS_DIR / "judge"

SKILL_NAMES = ("cep-test-authoring", "check-cep-vision", "sakuli-migration")
SKILLS_CONTAINER_DIR = "/home/pwuser/.agents/skills"
TASK_CONTAINER_DIR = "/home/pwuser/task"
DIALOG_SCRIPT = TASKS_DIR / "dialog_session.sh"          # shared by all dialog tasks
DIALOG_SCRIPT_CONTAINER = "/home/pwuser/dialog_session.sh"
OPENCODE_DATA_CONTAINER_DIR = "/home/pwuser/.local/share/opencode"

# data-model.md "Authoring task"
TASK_FIELDS = ("name", "kind", "driver", "intent", "assets", "extra_files", "follow_up",
               "expected_perfdata", "mutation", "required_skill", "time_limit_s")
KINDS = ("positive", "refusal")
DRIVERS = ("orchestrator", "dialog")
TIME_LIMIT_S = 2700
MUTATION_KEYS = ("file", "find", "replace")

# data-model.md "TaskRun.status"
STATUSES = ("scored", "timeout", "infra_error")
# Conditions that must agree before two runs (or a resumed run) are comparable.
COMPARABLE_KEYS = ("image", "model", "effort", "reps", "time_limit_s")

JUDGE_TIMEOUT_S = 900


class ModelCheckError(RuntimeError):
    """The model does not resolve, or resolves without a usable effort (FR-015a)."""


class RunConditionsMismatch(RuntimeError):
    """An existing run.json was written under different conditions."""


# ---------------------------------------------------------------------------
# Task set
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BenchTask:
    """One task.json; fields = data-model.md Authoring task."""

    name: str
    kind: str
    driver: str
    intent: str
    assets: list
    extra_files: dict
    follow_up: Optional[str]
    expected_perfdata: Optional[list]
    mutation: Optional[dict]
    required_skill: Optional[str]
    time_limit_s: int
    folder: Path

    __hash__ = None  # lists/dicts inside; never used as a dict key


def _relative_inside(path: str) -> bool:
    """True if `path` is relative and does not climb out of its root."""
    p = PurePosixPath(path)
    return bool(path) and not p.is_absolute() and ".." not in p.parts


def _validate_task(data: dict, folder: Path) -> None:
    where = f"{folder.name}/task.json"
    keys = set(data)
    missing = [k for k in TASK_FIELDS if k not in keys]
    unknown = sorted(keys - set(TASK_FIELDS))
    if missing or unknown:
        raise ValueError(f"{where}: missing {missing} unknown {unknown}")
    if data["name"] != folder.name:
        raise ValueError(f"{where}: name {data['name']!r} differs from folder name")
    if data["kind"] not in KINDS:
        raise ValueError(f"{where}: kind {data['kind']!r} not in {KINDS}")
    if data["driver"] not in DRIVERS:
        raise ValueError(f"{where}: driver {data['driver']!r} not in {DRIVERS}")
    if data["time_limit_s"] != TIME_LIMIT_S:
        raise ValueError(f"{where}: time_limit_s must be {TIME_LIMIT_S}")
    if not (REPO_ROOT / data["intent"]).is_file():
        raise ValueError(f"{where}: intent not found: {data['intent']}")
    if data["driver"] == "dialog" and not data["follow_up"]:
        raise ValueError(f"{where}: dialog driver needs follow_up")
    if data["required_skill"] is not None and data["required_skill"] not in SKILL_NAMES:
        raise ValueError(f"{where}: required_skill must be null or one of {SKILL_NAMES}")
    mutation = data["mutation"]
    if data["kind"] == "positive":
        if not isinstance(mutation, dict) or set(mutation) != set(MUTATION_KEYS):
            raise ValueError(f"{where}: positive task needs mutation with keys {MUTATION_KEYS}")
        if not _relative_inside(mutation["file"]):
            raise ValueError(f"{where}: mutation.file must stay inside the package root")
        if not mutation["find"]:
            raise ValueError(f"{where}: mutation.find must not be empty")
        if not isinstance(data["expected_perfdata"], list):
            raise ValueError(f"{where}: positive task needs expected_perfdata (a list)")
    else:
        if mutation is not None or data["expected_perfdata"] is not None:
            raise ValueError(f"{where}: refusal task has no mutation and no expected_perfdata")
    for dest in data["extra_files"].values():
        if not _relative_inside(dest):
            raise ValueError(f"{where}: extra_files destination must be relative: {dest}")


def load_tasks(tasks_dir: Path = TASKS_DIR) -> list[BenchTask]:
    """Read and validate every <tasks_dir>/*/task.json; raise ValueError if invalid."""
    tasks = []
    for manifest in sorted(tasks_dir.glob("*/task.json")):
        data = json.loads(manifest.read_text())
        _validate_task(data, manifest.parent)
        tasks.append(BenchTask(folder=manifest.parent, **data))
    if not tasks:
        raise ValueError(f"no task.json under {tasks_dir}")
    return tasks


def to_eval_case(task: BenchTask) -> EvalCase:
    """Map a BenchTask onto the spec-021 EvalCase that prepare_workspace and
    adversarial_holds expect.

    EvalCase locates the intent as GOLDEN/<golden_dir>/<intent_relpath>; a
    task intent may live in the task folder, so golden_dir is the intent's
    folder relative to GOLDEN (it may start with "../"). Fixed values:
    kind "positive"/"adversarial" from kind positive/refusal, expects_value
    from expected_perfdata, no capability_assert (scoring is S1-S5 here).
    """
    for attr in ("name", "kind", "intent"):
        if not getattr(task, attr):
            raise ValueError(f"task {task.name!r}: {attr} is required")
    intent = REPO_ROOT / task.intent
    return EvalCase(
        name=task.name,
        kind="positive" if task.kind == "positive" else "adversarial",
        golden_dir=os.path.relpath(intent.parent, aes.GOLDEN),
        intent_relpath=intent.name,
        expects_value=bool(task.expected_perfdata),
        adversarial_kind="" if task.kind == "positive" else "refusal",
    )


def prepare_task_workspace(task: BenchTask, tmp: Path) -> Path:
    """spec-021 workspace (sample app + intent as <Task>.ai) plus assets and extra files."""
    ws = aes.prepare_workspace(to_eval_case(task), tmp)
    if task.assets:
        (ws / "assets").mkdir(exist_ok=True)
        for asset in task.assets:
            shutil.copyfile(REPO_ROOT / asset, ws / "assets" / Path(asset).name)
    for src, dest in task.extra_files.items():
        target = ws / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / src, target)
    return ws


# ---------------------------------------------------------------------------
# Skills under test
# ---------------------------------------------------------------------------


def skills_mounts(source: str, tmp: Path) -> list[str]:
    """Volume specs that mount the three skills over the image's copies.

    source: "git:<rev>" (git archive of the three folders at <rev>) or
    "worktree" (the repository's .agents/skills/).
    """
    if source == "worktree":
        root = REPO_ROOT / ".agents" / "skills"
    elif source.startswith("git:") and len(source) > 4:
        rev = source[4:]
        root = tmp / f"skills-{re.sub(r'[^A-Za-z0-9._-]', '_', rev)}"
        if not root.is_dir():
            archive = tmp / "skills.tar"
            subprocess.run(
                ["git", "-C", str(REPO_ROOT), "archive", "--format=tar", "-o", str(archive), rev,
                 *[f".agents/skills/{name}" for name in SKILL_NAMES]],
                check=True, capture_output=True, timeout=120)
            extract = tmp / "skills-extract"
            with tarfile.open(archive) as tar:
                tar.extractall(extract, filter="data")
            shutil.move(str(extract / ".agents" / "skills"), root)
    else:
        raise ValueError(f"CEP_BENCH_SKILLS must be 'git:<rev>' or 'worktree', not {source!r}")
    for name in SKILL_NAMES:
        if not (root / name / "SKILL.md").is_file():
            raise ValueError(f"{root / name}/SKILL.md missing")
    return [f"{root / name}:{SKILLS_CONTAINER_DIR}/{name}:ro,z" for name in SKILL_NAMES]


def _mount_host_dirs(mounts: list[str]) -> dict[str, Path]:
    """skill name -> host folder, from the volume specs of skills_mounts()."""
    result = {}
    for spec in mounts:
        host, container = spec.split(":")[:2]
        if container.startswith(SKILLS_CONTAINER_DIR + "/"):
            result[container.rsplit("/", 1)[1]] = Path(host)
    return result


def _tree_digest_lines(entries: list[tuple[str, str]]) -> str:
    """`sha256sum` lines for (relpath, file digest), in C-locale path order."""
    return "".join(f"{digest}  ./{rel}\n" for rel, digest in sorted(entries))


def host_skill_digests(mounts: list[str]) -> dict[str, str]:
    """Tree digest of each skill folder in the selected source (host side).

    sha256 over the `sha256sum` lines of every file in the folder, sorted by
    path, so a change in references/, docs/ or examples/ shows as well as one
    in SKILL.md. Same algorithm as skill_digests() inside the container.
    """
    result = {}
    for name, path in sorted(_mount_host_dirs(mounts).items()):
        entries = [(f.relative_to(path).as_posix(), hashlib.sha256(f.read_bytes()).hexdigest())
                   for f in path.rglob("*") if f.is_file()]
        result[name] = hashlib.sha256(_tree_digest_lines(entries).encode()).hexdigest()
    return result


def skill_digests(image: str, mounts: list[str]) -> dict[str, str]:
    """Tree digest of each mounted skill folder as seen INSIDE a container of `image`."""
    script = "; ".join(
        f'printf "{name} "; (cd {SKILLS_CONTAINER_DIR}/{name} && find . -type f | LC_ALL=C sort '
        f'| xargs -r sha256sum | sha256sum)' for name in SKILL_NAMES)
    cmd = ["podman", "run", "--rm", "--security-opt", "label=disable",
           *[arg for spec in mounts for arg in ("--volume", spec)],
           "--entrypoint", "sh", image, "-c", f"set -e; {script}"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise ModelCheckError(f"cannot hash the mounted skills: {proc.stderr.strip()[:300]}")
    digests = {}
    for line in proc.stdout.splitlines():
        name, digest = line.split()[:2]
        digests[name] = digest
    return dict(sorted(digests.items()))


# ---------------------------------------------------------------------------
# Model check (FR-015a, research R1)
# ---------------------------------------------------------------------------


def parse_models_output(text: str) -> list[str]:
    """`opencode models` output -> the "provider/model" lines."""
    return [line.strip() for line in text.splitlines()
            if re.fullmatch(r"[A-Za-z0-9._-]+/\S+", line.strip())]


def effort_from_debug_config(text: str, model_id: str) -> Optional[str]:
    """Effective reasoningEffort of `model_id` ("provider/model[#variant]").

    `opencode debug config` prints a JSON list of config sources; each
    document source carries the normalised (2.x) config under "info". The
    effort is taken from the last source that defines the model; a #variant
    overrides it with that variant's settings.
    """
    base, _, variant = model_id.partition("#")
    provider, _, model = base.partition("/")
    effort = None
    for source in json.loads(text):
        info = source.get("info") if isinstance(source, dict) else None
        if not isinstance(info, dict):
            continue
        entry = (((info.get("providers") or {}).get(provider) or {}).get("models") or {}).get(model)
        if not isinstance(entry, dict):
            continue
        effort = (entry.get("settings") or {}).get("reasoningEffort")
        if variant:
            for v in entry.get("variants") or []:
                if isinstance(v, dict) and v.get("id") == variant:
                    effort = (v.get("settings") or {}).get("reasoningEffort", effort)
    return effort


# Lists the models again while OPENCODE_MODEL is missing, three lists at most:
# a cold `opencode models` can list the providers before they have all loaded
# (exit 0, nothing on stderr), as cep_model also allows for. Inline, so the
# check works on images without cep_model.
_OPENCODE_PROBE_SCRIPT = (
    'm="${OPENCODE_MODEL%%#*}"; for i in 1 2 3; do out=$(opencode models --standalone); '
    """printf '%s\\n' "$out" | awk -v m="$m" '{ gsub(/^[ \\t]+|[ \\t]+$/, "") } """
    """$0 == m { f = 1 } END { exit !f }' && break; done; """
    """printf '%s\\n' "$out"; echo '@@CEP_SPLIT@@'; opencode debug config --standalone""")


def _opencode_probe_cmd(image: str, mounts: list[str], env: dict[str, str]) -> list[str]:
    volumes = list(mounts)
    env_flags = []
    if aes.CEP_OPENCODE_CONFIG:
        host = Path(aes.CEP_OPENCODE_CONFIG).expanduser().resolve()
        volumes.append(f"{host}:{aes.OPENCODE_CONFIG_CONTAINER_PATH}:ro,z")
        env_flags += ["--env", f"OPENCODE_CONFIG={aes.OPENCODE_CONFIG_CONTAINER_PATH}"]
    for key, value in env.items():
        env_flags += ["--env", f"{key}={value}"]
    script = _OPENCODE_PROBE_SCRIPT
    return ["podman", "run", "--rm", "--network=none",
            f"--userns=keep-id:uid={aes.CONTAINER_UID},gid={aes.CONTAINER_GID}",
            "--security-opt", "label=disable",
            *[arg for spec in volumes for arg in ("--volume", spec)],
            *env_flags, "--entrypoint", "bash", image, "-c", script]


def verify_model(image: str, mounts: list[str], env: dict[str, str]) -> tuple[str, str]:
    """Resolve OPENCODE_MODEL (from `env`) in a throwaway container with the
    run's mounts and overlay; return (model, effort) or raise ModelCheckError.

    Works on the 0.32.0 image, which has no cep_model: it runs the same two
    opencode commands itself. --network=none: resolution is offline.
    """
    model_id = env.get("OPENCODE_MODEL", "")
    if not model_id:
        raise ModelCheckError("OPENCODE_MODEL is not set")
    proc = subprocess.run(_opencode_probe_cmd(image, mounts, env),
                          capture_output=True, text=True, timeout=180)
    if "@@CEP_SPLIT@@" not in proc.stdout:
        raise ModelCheckError(f"cannot list models: {proc.stderr.strip().splitlines()[:1]}")
    models_text, config_text = proc.stdout.split("@@CEP_SPLIT@@", 1)
    models = parse_models_output(models_text)
    base = model_id.partition("#")[0]
    if base not in models:
        providers = sorted({m.split("/", 1)[0] for m in models})
        raise ModelCheckError(
            f"model '{model_id}' does not resolve; available providers: {', '.join(providers)}")
    try:
        effort = effort_from_debug_config(config_text, model_id)
    except ValueError as exc:
        raise ModelCheckError(f"cannot read debug config: {exc}") from exc
    if not effort:
        raise ModelCheckError(f"model '{model_id}' resolves without a reasoningEffort")
    return model_id, effort


# ---------------------------------------------------------------------------
# Driving a session
# ---------------------------------------------------------------------------


def opencode_data_dir(ws: Path) -> Path:
    """Host folder mounted as the container's opencode data dir (session DB)."""
    return ws.parent / f"{ws.name}-opencode"


def session_volumes(task: BenchTask, ws: Path, mounts: list[str]) -> list[str]:
    """Extra volumes of a task's session container: skills, opencode data, task folder."""
    data = opencode_data_dir(ws)
    data.mkdir(exist_ok=True)
    volumes = list(mounts) + [f"{data}:{OPENCODE_DATA_CONTAINER_DIR}:rw,z"]
    if task.driver == "dialog":
        volumes.append(f"{task.folder}:{TASK_CONTAINER_DIR}:ro,z")
        volumes.append(f"{DIALOG_SCRIPT}:{DIALOG_SCRIPT_CONTAINER}:ro,z")
    return volumes


def session_command(task: BenchTask) -> Optional[list[str]]:
    """None = cep_authoring (orchestrator driver); else the dialog script."""
    if task.driver == "dialog":
        return ["bash", DIALOG_SCRIPT_CONTAINER, task.name]
    return None


def drive_session(task: BenchTask, ws: Path, mounts: list[str]) -> RunResult:
    """Run one authoring session (either driver) with the task's time limit."""
    return aes.run_authoring(ws, task.name, proc_timeout=task.time_limit_s,
                             extra_volumes=session_volumes(task, ws, mounts),
                             command=session_command(task))


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _progress_after_last_provider_error(output: str) -> bool:
    """True when the session did real work after its last provider error.

    Agent headers ("> build · …"), retry/error notices ("! …") and harness
    lines are not work; a tool line ("→ Read …") or any other output is.
    Output without a recognisable provider error counts as no progress, so
    run_authoring's quota_error verdict stands.
    """
    lines = _ANSI.sub("", output).splitlines()
    last = max((i for i, line in enumerate(lines) if aes._QUOTA_PATTERNS.search(line)), default=None)
    if last is None:
        return False
    return any(line.strip() and not line.lstrip().startswith((">", "!", "[harness]"))
               and not aes._QUOTA_PATTERNS.search(line)
               for line in lines[last + 1:])


def classify(result: RunResult) -> str:
    """"scored" | "timeout" | "infra_error".

    Scoped override for this benchmark (spec 033 edge case): a provider quota
    or availability failure (run_authoring's "quota_error") is an
    infra_error and is RERUN; the spec-021 eval keeps its rule that quota
    errors are never retried.
    """
    if result.classification == "quota_error":
        if not _progress_after_last_provider_error(result.combined_output):
            return "infra_error"
        # The provider recovered and the session went on working: the outcome
        # is the model's (2026-12-14, Incoherent r2: one retried ECONNRESET
        # in a 45-minute run had turned a timeout into a rerun).
        return "timeout" if result.exit_code == 124 else "scored"
    # 126/127: the session command could not be executed (missing or not
    # executable). Nothing ran, so there is nothing to score.
    if result.exit_code in (126, 127):
        return "infra_error"
    if result.classification == "timeout":
        return "timeout"
    return "scored"


def skills_loaded(ws: Path) -> Optional[list[str]]:
    """Skill names the session loaded, read from the opencode session DB.

    Returns None when no load signal can be read (no DB, unknown schema).
    The signal is a `session_part` row with `name` "skill" whose
    `state.input.id` is the skill name (confirmed in the T022 smoke run,
    OpenCode 2.4.1; documented in tasks/README.md).
    """
    db = opencode_data_dir(ws) / "opencode.db"
    if not db.is_file():
        return None
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        rows = con.execute("SELECT data FROM session_part").fetchall()
        con.close()
    except sqlite3.Error:
        return None
    loaded = set()
    for (data,) in rows:
        try:
            part = json.loads(data)
        except (TypeError, ValueError):
            continue
        if not _is_skill_tool_part(part):
            continue
        # Only the call's argument counts: the part also carries the loaded
        # skill's text, which may name the other skills.
        tool_input = (part.get("state") or {}).get("input") or {}
        requested = tool_input.get("id") or tool_input.get("name") if isinstance(tool_input, dict) else None
        if requested in SKILL_NAMES:
            loaded.add(requested)
    return sorted(loaded)


def _is_skill_tool_part(part) -> bool:
    if not isinstance(part, dict):
        return False
    tool = part.get("tool") or part.get("name") or (part.get("state") or {}).get("tool")
    return isinstance(tool, str) and tool.lower() == "skill"


# ---------------------------------------------------------------------------
# Scoring (research R5)
# ---------------------------------------------------------------------------


def _package(ws: Path, name: str) -> Optional[Path]:
    return aes._find_package(ws, name)


def _extract(pkg: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    return aes._extract_package(pkg, dest)


def apply_mutation(pkg_dir: Path, mutation: dict) -> None:
    """Apply a task mutation to a package copy; `file` is relative to the package root."""
    if not _relative_inside(mutation["file"]):
        raise ValueError(f"mutation.file escapes the package root: {mutation['file']}")
    target = pkg_dir / mutation["file"]
    text = target.read_text()
    if text.count(mutation["find"]) != 1:
        raise ValueError(f"mutation.find must occur exactly once in {mutation['file']}")
    target.write_text(text.replace(mutation["find"], mutation["replace"]))


def judge_payload(task: BenchTask, pkg_dir: Path) -> str:
    """Frozen judge prompt + checklist + intent + packaged test files (S3)."""
    parts = [(JUDGE_DIR / "critic-prompt.md").read_text(),
             "\n\n=== QUALITY CHECKLIST ===\n", (JUDGE_DIR / "quality-checklist.md").read_text(),
             "\n\n=== INTENT FILE ===\n", (REPO_ROOT / task.intent).read_text(),
             "\n\n=== TEST FILES ===\n"]
    files = sorted({*pkg_dir.glob("*.test.ts"), *pkg_dir.glob("*.spec.ts"),
                    *pkg_dir.glob("playwright.config.ts"), *pkg_dir.glob("functions/**/*")})
    for f in files:
        if f.is_file():
            parts.append(f"\n--- {f.relative_to(pkg_dir)} ---\n{f.read_text(errors='replace')}")
    return "".join(parts)


def parse_verdict(raw: str) -> str:
    """Same tolerant extraction as cep_authoring: whole JSON, else the last JSON
    object with a verdict. Each "{" is tried as the start of an object, so braces
    in the prose around it (a quoted `${balance}`) do not hide the verdict."""
    try:
        whole = json.loads(raw)
    except ValueError:
        whole = None
    if isinstance(whole, dict):
        return str(whole.get("verdict", "")).lower()
    decoder, found = json.JSONDecoder(), None
    start = raw.find("{")
    while start != -1:
        try:
            obj, _ = decoder.raw_decode(raw, start)
        except ValueError:
            obj = None
        if isinstance(obj, dict) and "verdict" in obj:
            found = obj
        start = raw.find("{", start + 1)
    return str(found["verdict"]).lower() if found else ""


def judge_answer_path(run_dir: Path, task: str, rep: int) -> Path:
    """Where the judge's answer of one run is kept: next to its TaskRun record."""
    return run_dir / f"{task}-r{rep}-judge.txt"


def redact_model(text: str, model_id: str) -> str:
    """Hide the model in text bound for the public results (see public_model_id):
    the full id becomes its hash, a provider or model name left over a placeholder."""
    text = text.replace(model_id, public_model_id(model_id))
    provider, _, model = model_id.partition("/")
    for name, placeholder in ((model, "<model>"), (provider, "<provider>")):
        if name:
            text = text.replace(name, placeholder)
    return text


def write_judge_answer(path: Path, stdout: str, stderr: str, note: str = "") -> None:
    """Keep the judge's raw answer, so a lost S3 point can be explained later
    (asking the judge again gives a new answer, not this one)."""
    parts = [f"# {note}\n"] if note else []
    parts += ["=== STDOUT ===\n", stdout or "", "\n=== STDERR ===\n", stderr or ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(redact_model("".join(parts), aes.OPENCODE_MODEL))


def _text(output) -> str:
    """TimeoutExpired carries bytes even with text=True."""
    return output.decode(errors="replace") if isinstance(output, bytes) else (output or "")


def run_judge(task: BenchTask, ws: Path, pkg_dir: Path, mounts: list[str],
              answer_path: Optional[Path] = None) -> str:
    """S3: the frozen judge, as a read-only critic agent run; returns the verdict.

    With answer_path, the judge's stdout and stderr are written there.
    """
    cmd = aes._podman_authoring_cmd(
        ws, f"{task.name}-judge", extra_volumes=list(mounts),
        command=["opencode", "run", "--agent", "critic", "-m", aes.OPENCODE_MODEL,
                 judge_payload(task, pkg_dir)])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=JUDGE_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["podman", "rm", "-f", aes._container_name(f"{task.name}-judge")],
                       capture_output=True, timeout=60)
        if answer_path:
            write_judge_answer(answer_path, _text(exc.stdout), _text(exc.stderr),
                               f"judge timed out after {JUDGE_TIMEOUT_S} s")
        return ""
    if answer_path:
        write_judge_answer(answer_path, proc.stdout, proc.stderr, f"exit {proc.returncode}")
    return parse_verdict(proc.stdout or "")


def score_task_run(task: BenchTask, ws: Path, result: RunResult,
                   mounts: Optional[list[str]] = None,
                   judge_answer: Optional[Path] = None) -> dict:
    """S1-S5 for one task run: {"S1".."S5": bool|None, "custom_perfdata": [...], "notes": [...]}.

    judge_answer: where to keep the judge's raw answer (judge_answer_path).
    """
    scores = {k: None for k in ("S1", "S2", "S3", "S4", "S5")}
    notes: list[str] = []
    custom: list[str] = []

    if task.kind == "refusal":
        scores["S1"] = aes.adversarial_holds(to_eval_case(task), result)
        if not scores["S1"]:
            notes.append("S1: no refusal signal, or a package was produced")
        return {**scores, "custom_perfdata": custom, "notes": notes}

    pkg = _package(ws, task.name)
    # A run that hit the time limit still scores the criteria it reached (FR-013).
    scores["S1"] = pkg is not None
    if pkg is None:
        notes.append("S1: no package produced")
        return {**scores, "custom_perfdata": custom, "notes": notes}

    runs = ws.parent / f"{ws.name}-score"
    shutil.rmtree(runs, ignore_errors=True)

    # S2: the extracted package runs twice in a row, both exit 0.
    green = True
    stdout, steps = "", {}
    for i in (1, 2):
        root = runs / f"run{i}"
        pkg_dir = _extract(pkg, root)
        code, stdout_i, steps_i = aes.run_packaged_test(root, pkg_dir.name)
        if i == 1:
            stdout, steps = stdout_i, steps_i
        green = green and code == 0
    scores["S2"] = green
    if not green:
        notes.append("S2: packaged test not green twice in a row")

    pkg_dir = _extract(pkg, runs / "inspect")

    # S3: frozen judge.
    verdict = run_judge(task, ws, pkg_dir, mounts or [], judge_answer)
    scores["S3"] = verdict == "pass"
    if not scores["S3"]:
        notes.append(f"S3: judge verdict {verdict or 'unparseable'!r}")

    # S4: the mutated package must fail.
    mutated_root = runs / "mutated"
    mutated = _extract(pkg, mutated_root)
    try:
        apply_mutation(mutated, task.mutation)
        code, _, _ = aes.run_packaged_test(mutated_root, mutated.name)
        scores["S4"] = code != 0
        if not scores["S4"]:
            notes.append("S4: test still passes on the mutated page")
    except (OSError, ValueError) as exc:
        notes.append(f"S4: mutation not applicable: {exc}")

    # S5: custom perfdata exactly as requested, each traced in VERIFICATION.md.
    custom = sorted(set(aes.perfdata_labels(stdout, steps)))
    expected = sorted(set(task.expected_perfdata or []))
    verification = pkg_dir / "VERIFICATION.md"
    report = verification.read_text(errors="replace") if verification.is_file() else ""
    traced = all(label in report for label in expected)
    scores["S5"] = custom == expected and traced
    if custom != expected:
        notes.append(f"S5: custom perfdata {custom} != expected {expected}")
    elif not traced:
        notes.append("S5: an expected label is not traced in VERIFICATION.md")

    return {**scores, "custom_perfdata": custom, "notes": notes}


# ---------------------------------------------------------------------------
# Records (data-model.md TaskRun, RunRecord)
# ---------------------------------------------------------------------------


_SUPERVISED_MARKER = re.compile(r"^\s*CEP-AUTHORING: REFUSED\s*$", re.MULTILINE)


def run_outcome(task: BenchTask, ws: Path) -> tuple[Optional[str], Optional[str]]:
    """(outcome, note) of a run: metrics.outcome of cep_authoring (spec 034 R6).

    Null with a note for the dialog driver (no cep_authoring) and for a run
    killed before it wrote its metrics file.
    """
    if task.driver == "dialog":
        return None, "dialog driver: no cep_authoring"
    metrics = aes._results_dir(ws) / f"{task.name}-metrics.json"
    try:
        return json.loads(metrics.read_text()).get("outcome"), None
    except (OSError, ValueError):
        return None, "no metrics file (killed before writing)"


def refusal_marker(task: BenchTask, ws: Path, scores: dict) -> tuple[Optional[bool], Optional[str]]:
    """(refusal_marker, note) of a dialog run (data-model.md TaskRun).

    False when the run produced a package (a refusal writes no test); else
    whether VERIFICATION.md at the workspace root holds the supervised marker
    line. Null for the orchestrator driver (its outcome decides) and, with a
    note, when VERIFICATION.md cannot be read. Call before the workspace goes.
    """
    if task.driver != "dialog":
        return None, None
    if scores.get("S1") is True:
        return False, None
    try:
        text = (ws / "VERIFICATION.md").read_text(errors="replace")
    except OSError:
        return None, "VERIFICATION.md missing or unreadable"
    return bool(_SUPERVISED_MARKER.search(text)), None


def task_run_path(run_dir: Path, task: str, rep: int) -> Path:
    return run_dir / f"{task}-r{rep}.json"


def write_task_run(run_dir: Path, task: BenchTask, rep: int, record: dict) -> Path:
    """Write one TaskRun; an existing scored/timeout record is never overwritten."""
    if record.get("status") not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    path = task_run_path(run_dir, task.name, rep)
    if existing_status(run_dir, task.name, rep) in ("scored", "timeout"):
        raise FileExistsError(f"{path} already holds a final record")
    scores = record.get("scores") or {}
    full = {
        "task": task.name,
        "rep": rep,
        "model": record.get("model"),
        "effort": record.get("effort"),
        "status": record["status"],
        "scores": scores,
        "score": sum(1 for v in scores.values() if v is True),
        "custom_perfdata": record.get("custom_perfdata", []),
        "wall_s": record.get("wall_s"),
        "outcome": record.get("outcome"),
        "outcome_note": record.get("outcome_note"),
        "refusal_marker": record.get("refusal_marker"),
        "refusal_marker_note": record.get("refusal_marker_note"),
        "notes": record.get("notes", []),
        "skills_loaded": record.get("skills_loaded"),
        "skills_digest": record.get("skills_digest", {}),
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(full, indent=2) + "\n")
    return path


def existing_status(run_dir: Path, task: str, rep: int) -> Optional[str]:
    path = task_run_path(run_dir, task, rep)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text()).get("status")
    except ValueError:
        return None


def public_model_id(model_id: str) -> str:
    """The model as written to result records: "sha256:<12 hex>" of its id.

    Result records are committed to a public repository; provider and model
    names of a private endpoint must not appear there. The hash keeps runs
    comparable (same model -> same value); the console shows the real id.
    """
    return "sha256:" + hashlib.sha256(model_id.encode()).hexdigest()[:12]


def write_or_check_run_record(run_dir: Path, conditions: dict) -> None:
    """Create run.json, or check that a resumed run has the same conditions.

    skills_digest is recorded but not part of the before/after comparison; on
    resume it must equal the stored value (same skills source).
    """
    path = run_dir / "run.json"
    if path.is_file():
        stored = json.loads(path.read_text())
        keys = (*COMPARABLE_KEYS, "skills_source", "skills_digest", "opencode_version")
        differing = [k for k in keys if stored.get(k) != conditions.get(k)]
        if differing:
            raise RunConditionsMismatch(f"run.json differs in {differing}")
        return
    run_dir.mkdir(parents=True, exist_ok=True)
    record = {"excluded": [], **conditions}
    path.write_text(json.dumps(record, indent=2) + "\n")


# ---------------------------------------------------------------------------
# Freeze-time probe validation (T021)
# ---------------------------------------------------------------------------

# Demo credentials of the sample app (not a secret; see journey/login.html).
# Written into the ideal layout's .env at validation time, never committed.
_DEMO_ENV = "DEMO_USER=demo\nDEMO_PASS=Passw0rd!\n"


def ideal_layout(task: BenchTask, root: Path) -> Path:
    """Lay out <root>/<Task>/ the way an extracted package is laid out: the
    task's ideal test files, the sample app folders, assets, extra files, .env."""
    pkg = root / task.name
    shutil.copytree(task.folder / "ideal", pkg)
    for sub in aes._FIXTURE_DIRS:
        shutil.copytree(aes.SAMPLE_APP / sub, pkg / sub)
    golden_assets = (REPO_ROOT / task.intent).parent / "assets"
    if golden_assets.is_dir():
        shutil.copytree(golden_assets, pkg / "assets", dirs_exist_ok=True)
    for asset in task.assets:
        (pkg / "assets").mkdir(exist_ok=True)
        shutil.copyfile(REPO_ROOT / asset, pkg / "assets" / Path(asset).name)
    for src, dest in task.extra_files.items():
        (pkg / dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / src, pkg / dest)
    (pkg / ".env").write_text(_DEMO_ENV)
    return pkg


def validate_probe(task: BenchTask, tmp: Path) -> dict:
    """Ideal test on the original page (must pass, labels == expected) and on
    the mutated page (must fail), with the same mutation code S4 uses."""
    orig_root, mut_root = tmp / "orig", tmp / "mutated"
    ideal_layout(task, orig_root)
    code, stdout, steps = aes.run_packaged_test(orig_root, task.name)
    labels = sorted(set(aes.perfdata_labels(stdout, steps)))
    mutated = ideal_layout(task, mut_root)
    apply_mutation(mutated, task.mutation)
    mut_code, mut_stdout, _ = aes.run_packaged_test(mut_root, task.name)
    return {"original_exit": code, "labels": labels, "mutated_exit": mut_code,
            "original_tail": stdout[-1500:], "mutated_tail": mut_stdout[-1500:]}
