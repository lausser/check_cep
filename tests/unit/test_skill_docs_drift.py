"""The skills' API and tooling references document exactly the shipped surface.

Sources of truth (shipped in the image):
- check-cep-vision: index.d.ts (VisionApi members, VisionOptions fields,
  exported types, constants), cross-checked with the exports of index.js;
- check-cep-helpers: the functions of index.d.ts;
- cep_authoring / cep_package: the options their argument parsers accept.

Documented items:
- check-cep-vision/docs/api-reference.md: `#### \\`name()\\`` headings for
  functions (vision and helpers), `### Name` headings for types, the field
  names inside the VisionOptions block, and the constants table;
- cep-test-authoring/references/tooling.md: every option of the two tools.

Both directions are checked: nothing shipped is undocumented, nothing
documented is missing from the code.
"""
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
# The tracked library sources the Dockerfile copies into the image; not
# node_modules/, which exists only after a local npm install (not in CI).
CONTAINER = REPO / "src" / "container"
VISION_DTS = (CONTAINER / "check-cep-vision" / "index.d.ts").read_text()
VISION_JS = (CONTAINER / "check-cep-vision" / "index.js").read_text()
HELPERS_DTS = (CONTAINER / "check-cep-helpers" / "index.d.ts").read_text()
IMAGE_BIN = REPO / "src" / "container" / "image"
SKILLS = REPO / ".agents" / "skills"
API_REFERENCE = SKILLS / "check-cep-vision" / "docs" / "api-reference.md"
TOOLING = SKILLS / "cep-test-authoring" / "references" / "tooling.md"


def _block(source, opener):
    """Body of the `{ ... }` block that follows `opener`."""
    start = source.index(opener)
    body_start = source.index("{", start) + 1
    depth, pos = 1, body_start
    while depth:
        depth += {"{": 1, "}": -1}.get(source[pos], 0)
        pos += 1
    return source[body_start:pos - 1]


# --- shipped surface ------------------------------------------------------------

def vision_functions():
    return set(re.findall(r"^\s+(\w+)\(", _block(VISION_DTS, "interface VisionApi"), re.M))


def vision_options():
    return set(re.findall(r"^\s+(\w+)\?:", _block(VISION_DTS, "interface VisionOptions"), re.M))


def vision_types():
    return set(re.findall(r"^export (?:interface|type) (\w+)", VISION_DTS, re.M))


def vision_constants():
    return set(re.findall(r"^\s+(DEFAULT_\w+):", _block(VISION_DTS, "interface VisionConstants"), re.M))


def vision_js_exports():
    exports = _block(VISION_JS, "module.exports")
    vision = _block(exports, "vision:")
    constants = set(re.findall(r"(DEFAULT_\w+)", _block(vision, "constants:")))
    functions = set(re.findall(r"^\s+(\w+),", vision.split("constants:")[0], re.M))
    return functions, constants


def helper_functions():
    return set(re.findall(r"^export function (\w+)\(", HELPERS_DTS, re.M))


def tool_options(tool):
    """Options accepted by the tool's `case` parser (cep_authoring) or usage line."""
    text = (IMAGE_BIN / tool).read_text()
    found = set()
    for pattern in re.findall(r"^\s+((?:-[\w-]+\|?)+)\)", text, re.M):
        found |= {opt for opt in pattern.split("|") if opt not in ("-*",)}
    return found


# --- documented surface ------------------------------------------------------------

def _doc(path):
    return path.read_text() if path.is_file() else ""


def documented_functions():
    return set(re.findall(r"^#### `(\w+)\(\)`", _doc(API_REFERENCE), re.M))


def documented_types():
    return set(re.findall(r"^### (\w+)\s*$", _doc(API_REFERENCE), re.M))


def documented_options():
    text = _doc(API_REFERENCE)
    match = re.search(r"interface VisionOptions \{(.*?)\n\}", text, re.S)
    return set(re.findall(r"^\s+(\w+)\?:", match.group(1), re.M)) if match else set()


def documented_constants():
    return set(re.findall(r"^\| `(DEFAULT_\w+)` \|", _doc(API_REFERENCE), re.M))


def documented_tool_options():
    """Options in the option table of the cep_authoring section (rows starting with a backticked option)."""
    match = re.search(r"^## cep_authoring\b(.*?)(?=^## )", _doc(TOOLING), re.S | re.M)
    rows = [line for line in (match.group(1) if match else "").splitlines() if line.startswith("| `-")]
    return {opt for row in rows for opt in re.findall(r"`(--?[a-z][\w-]*)", row.split("|")[1])}


# --- the checks ----------------------------------------------------------------------

def test_declarations_match_the_implementation():
    functions, constants = vision_js_exports()
    assert functions | {"constants"} == vision_functions() | {"constants"}
    assert constants == vision_constants()


def test_surface_extraction_is_not_empty():
    assert len(vision_functions()) >= 15 and "clickByImage" in vision_functions()
    assert {"region", "clickOffset", "timeoutMs"} <= vision_options()
    assert {"VisionOptions", "MatchResult"} <= vision_types()
    assert "cepLog" in helper_functions()
    assert {"-n", "--max-iterations", "--dry-run"} <= tool_options("cep_authoring")


def test_every_vision_function_is_documented_and_nothing_else():
    assert documented_functions() & (vision_functions() | helper_functions()) >= vision_functions()
    stray = documented_functions() - vision_functions() - helper_functions()
    assert not stray, f"documented but not shipped: {sorted(stray)}"


def test_every_helper_function_is_documented():
    assert helper_functions() <= documented_functions()


def test_types_match():
    assert documented_types() == vision_types()


def test_options_match():
    assert documented_options() == vision_options()


def test_constants_match():
    assert documented_constants() == vision_constants()


@pytest.mark.parametrize("tool", ["cep_authoring"])
def test_tool_options_match(tool):
    shipped = tool_options(tool) - {"-h", "--help"}
    assert shipped <= documented_tool_options()


def test_tooling_reference_documents_no_unknown_option():
    known = tool_options("cep_authoring")
    stray = documented_tool_options() - known
    assert not stray, f"documented but not accepted: {sorted(stray)}"


def test_cep_package_synopsis_matches():
    # cep_package takes no options, only an optional directory; a new option
    # or argument changes its usage line and must be documented too.
    usage = re.search(r'usage: (cep_package[^"]*)"', (IMAGE_BIN / "cep_package").read_text())
    assert usage, "usage line of cep_package not found"
    documented = re.findall(r"^(cep_package\b[^#\n]*?)\s*(?:#|$)", _doc(TOOLING), re.M)
    assert documented, "cep_package synopsis not found in tooling.md"
    assert set(documented) == {usage.group(1)}
