#!/usr/bin/env python3
"""Check that every version source agrees (spec 024 FR-014, contracts R-3).

- src/container/versions.env PLAYWRIGHT_VERSION is the single Playwright
  source; src/container/package.json must pin @playwright/test to exactly
  that version and src/container/package-lock.json must resolve to it.
- VERSION must equal the CEP_VERSION stamped into src/check_cep.
- Spec 034 FR-008: every package of the Dockerfile's AI_NODE_PACKAGES default
  has an exact @X.Y.Z version (after ${VAR} substitution from the ARG
  defaults) and none is @playwright/cli or chrome-devtools-mcp; the
  Dockerfile has no `git clone` and installs no `msedge` browser;
  every src/container/package.json dependency is an exact version or file:;
  the Makefile's OPENCODE_VERSION default equals the Dockerfile's.

Prints one line per conflict, `<file>: <found> (expected <value> from <source>)`,
and exits 1; exits 0 when everything is consistent.
"""
import argparse
import json
import os
import re
import sys

ENV_FILE = "src/container/versions.env"
PACKAGE_JSON = "src/container/package.json"
PACKAGE_LOCK = "src/container/package-lock.json"
VERSION_FILE = "VERSION"
PLUGIN = "src/check_cep"
DOCKERFILE = "src/container/Dockerfile"
MAKEFILE = "Makefile"

EXACT_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
# Exact pin for the other packages: a SemVer suffix is allowed because
# opencv-wasm's stable releases use it (4.3.0-10).
EXACT_PIN_RE = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")
ARG_DEFAULT_RE = re.compile(r'^\s*ARG\s+([A-Za-z_][A-Za-z0-9_]*)=(.*)$')
ARG_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
GIT_CLONE_RE = re.compile(r"\bgit\s+clone\b")
PLAYWRIGHT_INSTALL_MSEDGE_RE = re.compile(r"\bplaywright\s+install\b[^&;|]*\bmsedge")
MAKE_OPENCODE_RE = re.compile(r"^OPENCODE_VERSION\s*\?=\s*(\S+)\s*$", re.MULTILINE)
PLAYWRIGHT_CLI = "@playwright/cli"
CHROME_DEVTOOLS_MCP = "chrome-devtools-mcp"
CEP_VERSION_RE = re.compile(r'^CEP_VERSION = "(.*)"$', re.MULTILINE)


class SourceError(Exception):
    """A version source is missing or unreadable; the message names the file."""


def read_text(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            return f.read()
    except OSError as exc:
        raise SourceError(f"{rel}: cannot read ({exc.strerror})") from None


def read_json(root, rel):
    try:
        return json.loads(read_text(root, rel))
    except ValueError as exc:
        raise SourceError(f"{rel}: invalid JSON ({exc})") from None


def env_playwright_version(root):
    for line in read_text(root, ENV_FILE).splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key == "PLAYWRIGHT_VERSION" and value:
            return value
    raise SourceError(f"{ENV_FILE}: PLAYWRIGHT_VERSION missing")


def package_json_version(root):
    data = read_json(root, PACKAGE_JSON)
    try:
        return data["dependencies"]["@playwright/test"]
    except (KeyError, TypeError):
        raise SourceError(f"{PACKAGE_JSON}: no @playwright/test dependency") from None


def package_lock_version(root):
    data = read_json(root, PACKAGE_LOCK)
    try:
        return data["packages"]["node_modules/@playwright/test"]["version"]
    except (KeyError, TypeError):
        raise SourceError(f"{PACKAGE_LOCK}: no node_modules/@playwright/test entry") from None


def release_version(root):
    version = read_text(root, VERSION_FILE).strip()
    if not version:
        raise SourceError(f"{VERSION_FILE}: empty")
    return version


def stamped_version(root):
    stamps = CEP_VERSION_RE.findall(read_text(root, PLUGIN))
    if len(stamps) != 1:
        raise SourceError(f'{PLUGIN}: expected exactly one CEP_VERSION = "..." line, found {len(stamps)}')
    return stamps[0]


def logical_lines(text):
    """Dockerfile lines with `\\`-continuations joined, as Docker reads them."""
    return re.sub(r"\\\n\s*", " ", text).splitlines()


def dockerfile_arg_defaults(text):
    """ARG NAME=value defaults of the Dockerfile, quotes stripped (last one wins)."""
    defaults = {}
    for line in logical_lines(text):
        match = ARG_DEFAULT_RE.match(line)
        if match:
            defaults[match.group(1)] = match.group(2).strip().strip('"\'')
    return defaults


def resolve_args(value, defaults):
    """Substitute ${VAR}/$VAR from ARG defaults; unknown references stay as written."""
    def sub(match):
        name = match.group(1) or match.group(2)
        return defaults.get(name, match.group(0))
    return ARG_REF_RE.sub(sub, value)


def split_package_spec(spec):
    """'@scope/name@1.2.3' -> ('@scope/name', '1.2.3'); no version -> (spec, None)."""
    at = spec.rfind("@")
    if at <= 0:
        return spec, None
    return spec[:at], spec[at + 1:]


def ai_package_conflicts(text):
    defaults = dockerfile_arg_defaults(text)
    if "AI_NODE_PACKAGES" not in defaults:
        raise SourceError(f"{DOCKERFILE}: ARG AI_NODE_PACKAGES=... default missing")
    problems = []
    for spec in resolve_args(defaults["AI_NODE_PACKAGES"], defaults).split():
        name, version = split_package_spec(spec)
        if name == PLAYWRIGHT_CLI:
            problems.append(f"{DOCKERFILE}: AI_NODE_PACKAGES {spec} "
                            "(expected none, the CLI comes from the image's Playwright)")
        elif name == CHROME_DEVTOOLS_MCP:
            problems.append(f"{DOCKERFILE}: AI_NODE_PACKAGES {spec} "
                            "(expected none, exploration uses playwright cli)")
        elif version is None or not EXACT_PIN_RE.match(version):
            problems.append(f"{DOCKERFILE}: AI_NODE_PACKAGES {spec} (expected an exact @X.Y.Z version)")
    return problems


def git_clone_conflicts(text):
    return [f"{DOCKERFILE}: git clone on line {number} "
            "(expected no git clone, components come from pinned packages)"
            for number, line in enumerate(text.splitlines(), start=1)
            if not line.lstrip().startswith("#") and GIT_CLONE_RE.search(line)]


def numbered_logical_lines(text):
    """(first physical line number, logical line) with `\\`-continuations joined."""
    start, parts = None, []
    for number, line in enumerate(text.splitlines(), start=1):
        if start is None:
            start = number
        if line.rstrip().endswith("\\"):
            parts.append(line.rstrip()[:-1])
            continue
        parts.append(line)
        yield start, " ".join(parts)
        start, parts = None, []
    if parts:
        yield start, " ".join(parts)


def msedge_conflicts(text):
    return [f"{DOCKERFILE}: playwright install msedge on line {number} "
            "(expected none, Edge is not shipped)"
            for number, line in numbered_logical_lines(text)
            if not line.lstrip().startswith("#") and PLAYWRIGHT_INSTALL_MSEDGE_RE.search(line)]


def container_dependency_conflicts(root):
    data = read_json(root, PACKAGE_JSON)
    deps = data.get("dependencies") if isinstance(data, dict) else None
    if not isinstance(deps, dict):
        raise SourceError(f"{PACKAGE_JSON}: no dependencies object")
    # @playwright/test has its own, stricter check against versions.env.
    return [f"{PACKAGE_JSON}: {name} {value} (expected an exact version or file:)"
            for name, value in deps.items()
            if name != "@playwright/test"
            and not (isinstance(value, str) and (value.startswith("file:") or EXACT_PIN_RE.match(value)))]


def opencode_conflicts(root, dockerfile_text):
    docker = dockerfile_arg_defaults(dockerfile_text).get("OPENCODE_VERSION")
    if not docker:
        raise SourceError(f"{DOCKERFILE}: ARG OPENCODE_VERSION=... default missing")
    found = MAKE_OPENCODE_RE.findall(read_text(root, MAKEFILE))
    if len(found) != 1:
        raise SourceError(f"{MAKEFILE}: expected exactly one OPENCODE_VERSION ?= ... line, found {len(found)}")
    if found[0] != docker:
        return [f"{MAKEFILE}: OPENCODE_VERSION {found[0]} (expected {docker} from {DOCKERFILE})"]
    return []


def pin_conflicts(root):
    """Spec 034 FR-008 conflicts; an unreadable source is one conflict line."""
    problems = []
    try:
        dockerfile = read_text(root, DOCKERFILE)
    except SourceError as exc:
        problems.append(str(exc))
        dockerfile = None
    if dockerfile is not None:
        for collect in (lambda: ai_package_conflicts(dockerfile),
                        lambda: git_clone_conflicts(dockerfile),
                        lambda: msedge_conflicts(dockerfile),
                        lambda: opencode_conflicts(root, dockerfile)):
            try:
                problems.extend(collect())
            except SourceError as exc:
                problems.append(str(exc))
    try:
        problems.extend(container_dependency_conflicts(root))
    except SourceError:
        pass  # already reported by the Playwright check, which reads the same file
    return problems


def check(root):
    """Return the list of conflict lines (empty when consistent)."""
    problems = []

    try:
        playwright = env_playwright_version(root)
    except SourceError as exc:
        problems.append(str(exc))
        playwright = None
    for rel, reader in ((PACKAGE_JSON, package_json_version), (PACKAGE_LOCK, package_lock_version)):
        try:
            found = reader(root)
        except SourceError as exc:
            problems.append(str(exc))
            continue
        if playwright is None:
            continue
        if rel == PACKAGE_JSON and not EXACT_VERSION_RE.match(found):
            problems.append(f"{rel}: {found} (expected exact {playwright} from {ENV_FILE})")
        elif found != playwright:
            problems.append(f"{rel}: {found} (expected {playwright} from {ENV_FILE})")

    try:
        version = release_version(root)
    except SourceError as exc:
        problems.append(str(exc))
        version = None
    try:
        stamped = stamped_version(root)
    except SourceError as exc:
        problems.append(str(exc))
        stamped = None
    if version is not None and stamped is not None and stamped != version:
        problems.append(f"{PLUGIN}: CEP_VERSION {stamped} (expected {version} from {VERSION_FILE})")

    problems.extend(pin_conflicts(root))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        help="repository root (default: the checkout containing this script)")
    args = parser.parse_args(argv)
    problems = check(args.root)
    for line in problems:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
