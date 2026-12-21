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


def test_language_rules_stay_in_the_critic_prompt_and_the_skill():
    """Without its own rule the critic passed a test built on the intent's
    translations 3 of 3 times (spec 035, research R14)."""
    skill = ROOT / ".agents" / "skills" / "cep-test-authoring"

    def flat(path):
        return " ".join(path.read_text().split())
    critic = flat(skill / "references" / "critic-prompt.md")
    assert "A translation in parentheses after a label is an explanation, not a label." in critic
    assert "every quoted label is used as quoted (point 7)" in critic
    assert "the browser language and time zone match the identity (point 8)" in critic
    rules = flat(skill / "SKILL.md")
    assert "A translation in parentheses explains a label; never use it" in rules
    # A label the site words differently: the critic sees only the test files,
    # so the test itself has to name the quoted label (FR-011).
    assert "use the page's wording, with a comment beside it" in rules
    assert "without the comment it is a failure" in critic
    # With only "in the same language" the AI took the comment as a licence for
    # translations, and the critic passed that 4 of 4 times.
    assert 'Different languages (intent "Anmelden", test "Sign in"): always a failure.' in critic
    assert 'only in another language (intent "Anmelden", page "Sign in"): refuse' in rules
    assert "not even with a comment" in " ".join(
        (ROOT / "src/container/image/cep_authoring").read_text().replace("\\\n", "").split())


def test_start_address_rule_stays_in_the_critic_prompt_and_the_skill():
    """Without it the AI found the German shop at /shop, tested that instead of
    the intent's English /en, and the critic passed it (spec 035, FR-012)."""
    skill = ROOT / ".agents" / "skills" / "cep-test-authoring"
    rules = " ".join((skill / "SKILL.md").read_text().split())
    critic = " ".join((skill / "references" / "critic-prompt.md").read_text().split())
    assert "The test starts at the intent's Target URL" in rules
    assert "The test must open the intent's `## Target URL` first." in critic
    assert "the test starts at the intent's Target URL (point 9)" in critic


def test_consent_dialog_rules_stay_in_the_critic_prompt_and_the_skill():
    """The AI saw a shop's cookie dialog only once, because its exploration
    session kept the consent cookie, and wrote a test that skips the dialog when
    absent although a success criterion required it; sites that show it only
    sometimes need the tolerant form (2026-12-21)."""
    skill = ROOT / ".agents" / "skills" / "cep-test-authoring"

    def flat(path):
        return " ".join(path.read_text().split())
    rules = flat(skill / "SKILL.md")
    assert "judge whether a dialog appears in fresh sessions" in rules
    assert "`references/consent-dialogs.md`" in rules
    consent = flat(skill / "references" / "consent-dialogs.md")
    assert "`playwright-cli -s=fresh1 open <url>`" in consent
    assert "page.addLocatorHandler" in consent and "**Conflict**: do not make the test tolerant" in consent
    critic = flat(skill / "references" / "critic-prompt.md")
    assert "Skipping it when it is absent" in critic
    assert "A tolerant test without that record is a failure." in critic
    assert "required or tolerated as the intent says (point 10)" in critic
    checklist = flat(skill / "references" / "quality-checklist.md")
    assert "All thirteen items" in checklist and "Consent dialog as the intent says" in checklist
    template = flat(skill / "references" / "intent-template.ai")
    assert "If a cookie dialog appears, accept it." in template
