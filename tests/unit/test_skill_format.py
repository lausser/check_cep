"""Mechanical format rules for the three project skills (no image needed).

The rules are the ⚙ items of the skills contract: front matter, banned
identifiers, perfdata label names, the perfdata rule and its checklist item,
and worked examples that emit only requested values.
"""
import re
from pathlib import Path

import pytest

SKILLS_DIR = Path(__file__).resolve().parents[2] / ".agents" / "skills"
SKILL_NAMES = ("cep-test-authoring", "check-cep-vision", "sakuli-migration")
TEXT_SUFFIXES = {".md", ".ts", ".js", ".mjs", ".ai", ".html", ".json", ".txt"}

def _text_files(skill):
    root = SKILLS_DIR / skill
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES)


def _front_matter(skill):
    text = (SKILLS_DIR / skill / "SKILL.md").read_text()
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, f"{skill}: SKILL.md has no front matter"
    fields = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        assert sep and not line.startswith((" ", "\t")), f"{skill}: front matter line is not 'key: value': {line!r}"
        fields[key.strip()] = value.strip()
    return fields


# --- front matter ------------------------------------------------------------

@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_front_matter_has_only_name_and_description(skill):
    assert set(_front_matter(skill)) == {"name", "description"}


@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_name_matches_folder_and_pattern(skill):
    name = _front_matter(skill)["name"]
    assert name == skill
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) and len(name) <= 64


@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_description_is_short_and_has_no_keyword_list(skill):
    description = _front_matter(skill)["description"]
    assert 1 <= len(description) <= 1024
    assert "Triggers on" not in description


@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_skill_md_is_at_most_200_lines(skill):
    lines = (SKILLS_DIR / skill / "SKILL.md").read_text().splitlines()
    assert len(lines) <= 200, f"{skill}/SKILL.md has {len(lines)} lines"


# --- banned identifiers --------------------------------------------------------

BANNED = re.compile(r"\bFR-\d+|\bSC-\d+|\bspec[ -]\d{3}\b", re.I)


@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_no_spec_identifiers(skill):
    hits = [f"{p.relative_to(SKILLS_DIR)}:{n}: {m.group(0)}"
            for p in _text_files(skill)
            for n, line in enumerate(p.read_text().splitlines(), 1)
            for m in [BANNED.search(line)] if m]
    assert not hits, "\n".join(hits)


# --- perfdata label names ------------------------------------------------------

_LABEL_PATTERNS = (
    re.compile(r"NagiosPerfData:\s*'([^']+)'"),
    re.compile(r"""type:\s*["'`]perfdata_([^"'`]+)["'`]"""),
    re.compile(r"""'([^'\s=]+)'=(?:\d|\$\{|<)"""),
)
_STEP_TITLE = re.compile(r"""test\.step\(\s*(["'`])([^"'`]+)\1""")
SNAKE = re.compile(r"[a-z0-9_]+")
DURATION_NAMES = re.compile(r"(?:[a-z0-9_]+_)?test_duration|run_duration")


def value_labels(text):
    """Labels in the text; format placeholders such as '<label>' are not labels."""
    return {m.group(1) for pattern in _LABEL_PATTERNS for m in pattern.finditer(text)
            if not re.fullmatch(r"<[^>]+>", m.group(1))}


def step_titles(text):
    return {m.group(2) for m in _STEP_TITLE.finditer(text)}


def _labels_by_file(skill):
    for path in _text_files(skill):
        text = path.read_text()
        yield path.relative_to(SKILLS_DIR), value_labels(text), step_titles(text)


@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_perfdata_labels_and_step_titles_are_snake_case(skill):
    bad = [f"{rel}: {label!r}" for rel, values, steps in _labels_by_file(skill)
           for label in sorted(values | steps) if not SNAKE.fullmatch(label)]
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_duration_labels_use_the_generated_names(skill):
    bad = [f"{rel}: {label!r}" for rel, values, _ in _labels_by_file(skill)
           for label in sorted(values)
           if re.search(r"duration|(^|_)time$", label) and not DURATION_NAMES.fullmatch(label)]
    assert not bad, "\n".join(bad)


def test_label_extraction_sees_all_three_forms():
    text = ("NagiosPerfData: 'Alpha'=1\n"
            "annotations.push({ type: 'perfdata_beta', description: '2' })\n"
            "| `'gamma'=3ms` |\n"
            "await test.step('Open Page', async () => {})")
    assert value_labels(text) == {"Alpha", "beta", "gamma"}
    assert value_labels("NagiosPerfData: '<label>'=<number>") == set()
    assert step_titles(text) == {"Open Page"}


# --- the perfdata rule and its checklist item ----------------------------------

AUTHORING = SKILLS_DIR / "cep-test-authoring"


def test_quality_checklist_has_the_unrequested_perfdata_item():
    assert "No unrequested perfdata" in (AUTHORING / "references" / "quality-checklist.md").read_text()


@pytest.mark.parametrize("needle", [r"--warningx", r"--criticalx", r"placeholder",
                                    r"without a name|no name|not named|unnamed"])
def test_perfdata_rule_covers_thresholds_placeholders_and_unnamed_values(needle):
    assert re.search(needle, (AUTHORING / "SKILL.md").read_text(), re.I)


# --- worked examples emit only requested values --------------------------------

def _section(text, heading):
    match = re.search(rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return match.group(1) if match else ""


def _words(text):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def unrequested_labels(intent_text, test_text):
    """Labels a test emits that the intent's Values to Capture does not name."""
    requested = _words(_section(intent_text, "Values to Capture"))
    return sorted(label for label in value_labels(test_text)
                  if _words(label.replace("_", " ")) not in requested)


def test_unrequested_labels_detects_an_extra_value():
    intent = "## Values to Capture\n\n- The available balance, in EUR.\n\n## Success Criteria\n"
    test = "NagiosPerfData: 'available_balance'=1\nNagiosPerfData: 'session_count'=2\n"
    assert unrequested_labels(intent, test) == ["session_count"]
    assert unrequested_labels(intent.replace("- The available balance, in EUR.", "(none)"),
                              "NagiosPerfData: 'available_balance'=1") == ["available_balance"]


EXAMPLES = sorted(p.parent for p in (AUTHORING / "examples").glob("*/intent.ai"))


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.name)
def test_worked_example_emits_only_requested_values(example):
    intent = (example / "intent.ai").read_text()
    tests = "\n".join(p.read_text() for p in sorted(example.rglob("*.ts")))
    assert unrequested_labels(intent, tests) == []


def test_there_are_worked_examples():
    assert EXAMPLES
