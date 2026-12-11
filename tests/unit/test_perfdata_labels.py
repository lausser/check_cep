"""Perfdata label generation (spec 031 US3; spec 023 FR-051, SC-007).

Every generated label is ASCII snake_case: `^[a-z0-9_]+$`. The first block
pins the labels of the single-suite layouts, the second covers the layouts
added by spec 023 (collisions, projects, uniqueness).
"""
import re

import pytest

from conftest import _cep_mod as cep


def _labels(steps):
    perfdata = cep.extract_perfdata_from_steps(steps)
    perfdata.extend(cep.extract_nagios_perfdata_from_stdout(steps))
    perfdata = cep.normalize_perfdata_labels(perfdata)
    if hasattr(cep, "ensure_unique_labels"):
        perfdata = cep.ensure_unique_labels(perfdata)
    return [p["label"] for p in perfdata]


def _result(steps=(), duration=100):
    return {"duration": duration, "steps": [{"title": t, "duration": 5, "steps": []} for t in steps]}


def _test(project="chromium", steps=(), annotations=()):
    return {"projectName": project, "results": [_result(steps)], "annotations": list(annotations)}


def _spec(title, tests):
    return {"title": title, "tests": tests}


def _suite(title, specs):
    return {"title": title, "specs": specs, "suites": []}


def _steps(*suites):
    return {"suites": list(suites)}


# ---------------------------------------------------------------------------
# Pinned labels of the single-suite layouts
# ---------------------------------------------------------------------------

PINNED_CASES = {
    "one_test_ts_suite": (
        _steps(_suite("login.test.ts", [_spec("logs in", [_test(steps=["open page", "submit"])])])),
        ["open_page", "submit", "test_duration"],
    ),
    "two_test_ts_suites": (
        _steps(_suite("a.test.ts", [_spec("first", [_test(steps=["go"])])]),
               _suite("b.test.ts", [_spec("second", [_test(steps=["go"])])])),
        ["a_first_go", "a_first_test_duration", "b_second_go", "b_second_test_duration"],
    ),
    "two_test_js_suites_unstripped": (
        _steps(_suite("a.test.js", [_spec("first", [_test()])]),
               _suite("b.test.js", [_spec("second", [_test()])])),
        ["a_test_js_first_test_duration", "b_test_js_second_test_duration"],
    ),
    "two_projects_one_spec": (
        _steps(_suite("login.test.ts", [_spec("logs in", [_test("alpha", ["go"]), _test("beta", ["go"])])])),
        ["logs_in_alpha_go", "logs_in_alpha_test_duration", "logs_in_beta_go", "logs_in_beta_test_duration"],
    ),
    "annotation_single_project": (
        _steps(_suite("shop.test.ts", [_spec("buys", [
            _test(annotations=[{"type": "perfdata_items", "description": "3"}])])])),
        ["test_duration", "items"],
    ),
}


@pytest.mark.parametrize("name", list(PINNED_CASES))
def test_pinned_labels(name):
    steps, expected = PINNED_CASES[name]
    assert _labels(steps) == expected


# ---------------------------------------------------------------------------
# New layouts (T045): .spec files, collisions, projects, uniqueness
# ---------------------------------------------------------------------------

NEW_CASES = {
    "spec_suites": (
        _steps(_suite("login.spec.ts", [_spec("logs in", [_test(steps=["go"])])]),
               _suite("checkout.spec.ts", [_spec("pays", [_test()])])),
        ["login_logs_in_go", "login_logs_in_test_duration", "checkout_pays_test_duration"],
    ),
    "basename_collision_uses_path": (
        _steps(_suite("login.spec.ts", [_spec("a", [_test()])]),
               _suite("sub/login.spec.ts", [_spec("a", [_test()])])),
        ["login_a_test_duration", "sub_login_a_test_duration"],
    ),
    "other_suffixes_stripped": (
        _steps(_suite("a.spec.mts", [_spec("x", [_test()])]),
               _suite("b.test.cjs", [_spec("x", [_test()])]),
               _suite("c.spec.tsx", [_spec("x", [_test()])])),
        ["a_x_test_duration", "b_x_test_duration", "c_x_test_duration"],
    ),
    # A setup project's file name keeps its suffix, as snake_case words.
    "setup_and_teardown_keep_their_suffix": (
        _steps(_suite("auth.setup.ts", [_spec("authenticate", [_test()])]),
               _suite("db.teardown.ts", [_spec("cleanup", [_test()])])),
        ["auth_setup_ts_authenticate_test_duration", "db_teardown_ts_cleanup_test_duration"],
    ),
    "annotation_per_project": (
        _steps(_suite("shop.spec.ts", [_spec("buys", [
            _test("a", annotations=[{"type": "perfdata_items", "description": "3"}]),
            _test("b", annotations=[{"type": "perfdata_items", "description": "4"}])])])),
        ["buys_a_test_duration", "buys_a_items", "buys_b_test_duration", "buys_b_items"],
    ),
}


@pytest.mark.parametrize("name", list(NEW_CASES))
def test_new_layout_labels(name):
    steps, expected = NEW_CASES[name]
    assert _labels(steps) == expected


def test_ensure_unique_labels():
    perfdata = [{"label": "x", "value": 1}, {"label": "x", "value": 2}, {"label": "x", "value": 3}]
    assert [p["label"] for p in cep.ensure_unique_labels(perfdata)] == ["x", "x_2", "x_3"]


@pytest.mark.parametrize("steps", [c[0] for c in list(PINNED_CASES.values()) + list(NEW_CASES.values())])
def test_no_duplicate_labels(steps):
    labels = _labels(steps)
    assert len(labels) == len(set(labels)), labels


def test_output_headers_follow_the_same_rule():
    def with_stdout(title):
        test = _test()
        test["results"][0]["stdout"] = [{"text": "hello"}]
        return _suite(title, [_spec("a", [test])])
    output, _ = cep.extract_output_from_steps(
        _steps(with_stdout("login.spec.ts"), with_stdout("sub/login.spec.ts"), with_stdout("x.test.js")))
    assert "__Stdout login - a__" in output
    assert "__Stdout sub login - a__" in output
    assert "__Stdout x.test.js - a__" in output


def test_ensure_unique_labels_skips_suffixes_already_taken():
    perfdata = [{"label": "x", "value": 1}, {"label": "x", "value": 2}, {"label": "x_2", "value": 3}]
    labels = [p["label"] for p in cep.ensure_unique_labels(perfdata)]
    assert labels == ["x", "x_3", "x_2"]


def test_every_generated_label_is_snake_case():
    for steps, _ in list(PINNED_CASES.values()) + list(NEW_CASES.values()):
        for label in _labels(steps):
            assert re.match(r"^[a-z0-9_]+$", label), label


def test_a_step_named_like_an_old_suffix_is_not_truncated():
    steps = _steps(_suite("t.test.ts", [_spec("s", [_test(steps=["avg_cm", "x_sd"])])]))
    assert _labels(steps) == ["avg_cm", "x_sd", "test_duration"]


def test_single_test_prefix_is_removed_from_the_start_only():
    # the spec title "go" is the prefix; a step "go go" must keep its second "go"
    steps = _steps(_suite("t.test.ts", [_spec("go", [_test(steps=["x go"])])]))
    assert _labels(steps) == ["x_go", "test_duration"]


def test_custom_labels_from_stdout_are_not_converted():
    steps = _steps(_suite("t.test.ts", [_spec("s", [_test()])]))
    steps["suites"][0]["specs"][0]["tests"][0]["results"][0]["stdout"] = [
        {"text": "NagiosPerfData: 'Cart Items'=3"}]
    assert "Cart Items" in _labels(steps)


def test_whole_run_label_names():
    steps = _steps(_suite("t.test.ts", [_spec("s", [_test()])]))
    assert "test_duration" in _labels(steps)
    assert "TestDuration" not in _labels(steps)


@pytest.mark.parametrize("title,expected", [
    ("Open product page", "open_product_page"),
    ("Leave as Auswählen (empty)", "leave_as_auswaehlen_empty"),
    ("ä ö ü ß", "ae_oe_ue_ss"),
    ("Ä Ö Ü", "ae_oe_ue"),
    ("é à ñ", "e_a_n"),
    ("Auswa\u0308hlen", "auswaehlen"),  # decomposed umlaut (NFD)
    ("LogIn", "login"),
    ("  --  trim me!! ", "trim_me"),
    ("step 1: login (2)", "step_1_login_2"),
    ("!!!", "step"),
    ("日本語", "step"),
    ("", "step"),
])
def test_snake(title, expected):
    assert cep.snake(title) == expected


def test_snake_results_are_ascii_labels():
    for title in ["Ünïcödé ✓", "a/b\\c", "tab\tnew\nline", "ｆｕｌｌｗｉｄｔｈ"]:
        assert re.match(r"^[a-z0-9_]+$", cep.snake(title)), title


def test_similar_titles_stay_distinct_through_the_uniqueness_guard():
    perfdata = [{"label": cep.snake("Log in"), "value": 1}, {"label": cep.snake("log-in"), "value": 2}]
    assert [p["label"] for p in cep.ensure_unique_labels(perfdata)] == ["log_in", "log_in_2"]


def test_untitled_steps_get_distinct_labels():
    steps = _steps(_suite("t.test.ts", [_spec("s", [_test(steps=["!!!", "???"])])]))
    assert _labels(steps) == ["step", "step_2", "test_duration"]
