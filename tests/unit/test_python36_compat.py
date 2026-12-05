"""The host plugin must run on Python 3.6 (CentOS 7, SLES 15, Rocky 8).

The development machine always has a modern Python, so these tests guard
the 3.6 constraints statically: no stdlib module or typing name that 3.6
lacks, and UTF-8 output under an ASCII (C locale) stdout.
"""
import ast
import io
import sys
from pathlib import Path

from conftest import _cep_mod as cep

PLUGIN = Path(__file__).resolve().parents[2] / "src" / "check_cep"

# Added after 3.6: importing any of these breaks the plugin on CentOS 7
MODULES_NEWER_THAN_36 = {
    "dataclasses", "contextvars", "importlib.resources", "importlib.metadata",
    "zoneinfo", "graphlib", "tomllib",
}
TYPING_NEWER_THAN_36 = {
    "Protocol", "runtime_checkable", "Literal", "Final", "final", "TypedDict",
    "Annotated", "ParamSpec", "TypeAlias", "Self", "OrderedDict",
}


def _imports():
    tree = ast.parse(PLUGIN.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, None
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                yield node.module, alias.name


def test_no_module_newer_than_python36():
    used = {mod for mod, _ in _imports()}
    assert not used & MODULES_NEWER_THAN_36


def test_no_typing_name_newer_than_python36():
    used = {name for mod, name in _imports() if mod == "typing"}
    assert not used & TYPING_NEWER_THAN_36


def test_utf8_stdio_rewraps_ascii_stdout(monkeypatch):
    raw = io.BytesIO()
    # keep the originals referenced, as sys.__stdout__ does in a real run:
    # a collected TextIOWrapper would close the shared buffer
    ascii_out = io.TextIOWrapper(raw, encoding="ascii")
    ascii_err = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
    monkeypatch.setattr(sys, "stdout", ascii_out)
    monkeypatch.setattr(sys, "stderr", ascii_err)
    cep._utf8_stdio()
    assert cep.nagios_exit("OK", "test Prüfung succeeded", "", "Schritt „Login“…") == 0
    sys.stdout.flush()
    assert raw.getvalue() == "OK - test Prüfung succeeded\nSchritt „Login“…\n".encode("utf-8")


def test_utf8_stdio_keeps_utf8_stdout(monkeypatch):
    stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", stream)
    cep._utf8_stdio()
    assert sys.stdout is stream
