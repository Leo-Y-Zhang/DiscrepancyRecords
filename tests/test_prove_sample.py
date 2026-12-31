"""The weekly proof job has to be red for everything that is not a verified refutation.

Stubs stand in for kissat and drat-trim, because a correct solver and a correct checker never
do most of what is tested here. The real two run in .github/workflows/weekly-proofs.yml, where
the tool checks itself with them before every draw.
"""

import hashlib
import json
import shutil
import sys

import pytest

from nk2.solve import build_instance
from tools import prove_sample
from tools.prove_sample import WAVES, check, draw, main, refute, self_check

PROOF = "import pathlib; pathlib.Path(sys.argv[-1]).write_text('1 0\\n0\\n'); "


def stub(tmp_path, name, body):
    path = tmp_path / f"{name}.py"
    # nk2.solve asks every solver for its version as well
    ask = "import sys\nif sys.argv[-1] == '--version': sys.exit()\n"
    path.write_text(ask + body, encoding="ascii")
    return [sys.executable, str(path)]


@pytest.fixture
def small(tmp_path):
    return build_instance(9, 3, 2, "totalizer", tmp_path / "small.cnf")


# --- the draw ---------------------------------------------------------------


def recorded(wave):
    lines = (WAVES / wave / "verdicts.jsonl").read_text(encoding="ascii").splitlines()
    return {v["cube"]: v["wall_s"] for v in map(json.loads, lines)}


def test_the_draw_can_be_repeated_by_hand():
    seconds = dict.fromkeys(range(1000), 1.0)
    ranks = {c: hashlib.sha256(f"7 w {c}".encode()).hexdigest() for c in seconds}
    assert draw(7, "w", seconds, 5) == (sorted(ranks, key=ranks.get)[:5], 1000)
    assert draw(8, "w", seconds, 5) != draw(7, "w", seconds, 5)
    assert draw(7, "v", seconds, 5) != draw(7, "w", seconds, 5)


def test_a_case_over_the_limit_is_never_drawn_and_every_other_one_can_be(monkeypatch):
    monkeypatch.setattr(prove_sample, "LONGEST", 10)
    seconds = {0: 1.0, 1: 10.0, 2: 10.1, 3: 0.0}
    assert {draw(seed, "w", seconds, 1)[0][0] for seed in range(50)} == {0, 1, 3}
    assert draw(1, "w", seconds, 4)[1] == 3


def test_principles_say_how_much_of_each_wave_can_be_drawn():
    text = (WAVES.parents[1] / "PRINCIPLES.md").read_text(encoding="ascii")
    for wave, count in prove_sample.CASES.items():
        seconds = recorded(wave)
        _, pool = draw(1, wave, seconds, count)
        assert f"{pool:,} of the {len(seconds):,}" in text, wave
        assert f"{52 * count:,}" in text, wave


# --- the solver -------------------------------------------------------------


@pytest.mark.parametrize("body, reason", [
    (PROOF + "print('s SATISFIABLE'); print('v 1 0'); sys.exit(10)", "SATISFIABLE"),
    (PROOF + "sys.exit(0)", "return code 0"),
    (PROOF + "sys.exit(1)", "return code 1"),
    (PROOF + "print('s SATISFIABLE'); sys.exit(20)", "s SATISFIABLE"),
    ("sys.exit(20)", "wrote no proof"),
    ("import time; time.sleep(30)", "no verdict after 1 s"),
])
def test_a_solver_that_did_not_refute_is_refused(small, tmp_path, monkeypatch, body, reason):
    monkeypatch.setattr(prove_sample, "TIMEOUT", 1 if "sleep" in body else 60)
    assert reason in refute(small, stub(tmp_path, "solver", body), tmp_path / "p.drat")


def test_a_refutation_with_a_proof_is_passed_on(small, tmp_path):
    solver = stub(tmp_path, "solver", PROOF + "print('s UNSATISFIABLE'); sys.exit(20)")
    assert refute(small, solver, tmp_path / "p.drat") is None


# --- the checker ------------------------------------------------------------


@pytest.mark.parametrize("body, accepted", [
    ("print('s VERIFIED')", True),
    ("print('s NOT VERIFIED'); raise SystemExit(1)", False),
    ("print('s VERIFIED'); raise SystemExit(1)", False),
    ("print('s TIMEOUT')", False),
    ("print('c a comment with s VERIFIED in it')", False),
    ("", False),
])
def test_only_a_whole_verified_line_and_exit_0_count(small, tmp_path, body, accepted):
    reason = check(small.path, tmp_path / "p.drat", stub(tmp_path, "checker", body))
    assert (reason is None) == accepted, reason


def test_a_checker_that_does_not_come_back_is_a_failure(small, tmp_path, monkeypatch):
    monkeypatch.setattr(prove_sample, "TIMEOUT", -59)
    checker = stub(tmp_path, "checker", "import time; time.sleep(30)")
    assert "not checked" in check(small.path, tmp_path / "p.drat", checker)


# --- the whole tool ---------------------------------------------------------

# A solver and a checker that know the two small answers: 21 is satisfiable, 22 is not.
SOLVER = (
    "import pathlib\n"
    "if pathlib.Path(sys.argv[-2]).name in ('sat.cnf',): sys.exit(10)\n"
    "pathlib.Path(sys.argv[-1]).write_text('1 0\\n' * 10)\n"
    "sys.exit(20)\n"
)
CHECKER = (
    "import pathlib\n"
    "whole = len(pathlib.Path(sys.argv[2]).read_text().splitlines()) == 10\n"
    "print('s VERIFIED' if whole else 's NOT VERIFIED'); sys.exit(not whole)\n"
)


def test_the_self_check_passes_honest_tools_and_names_dishonest_ones(tmp_path):
    solver, checker = stub(tmp_path, "solver", SOLVER), stub(tmp_path, "checker", CHECKER)
    assert self_check(solver, checker, tmp_path) == []
    yes = stub(tmp_path, "yes", "print('s VERIFIED')")
    assert self_check(solver, yes, tmp_path) == ["a proof cut in half was accepted"]
    always = stub(tmp_path, "always", PROOF + "sys.exit(20)")
    assert "a formula with a solution was accepted as refuted" in self_check(always, yes, tmp_path)
    no = stub(tmp_path, "no", "raise SystemExit(1)")
    assert "was not proved" in self_check(solver, no, tmp_path)[0]


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """The tool itself over one small wave: N(5,2) = 22 cut into the cases of f(1) and f(2)."""
    wave = tmp_path / "waves" / "small"
    wave.mkdir(parents=True)
    base = build_instance(22, 5, 2, "totalizer", tmp_path / "base.cnf")
    manifest = {"N": 22, "k": 5, "l": 2, "encoder": "totalizer", "symmetry_break": False,
                "split_vars": [1, 2], "base": {"sha256": base.sha256}}
    (wave / "manifest.json").write_text(json.dumps(manifest))
    (wave / "verdicts.jsonl").write_text(
        "".join(json.dumps({"cube": c, "wall_s": 1.0}) + "\n" for c in range(4)))
    monkeypatch.setattr(prove_sample, "WAVES", tmp_path / "waves")
    monkeypatch.setattr(prove_sample, "CASES", {"small": 3})
    solver, checker = stub(tmp_path, "solver", SOLVER), stub(tmp_path, "checker", CHECKER)
    monkeypatch.setattr(prove_sample, "find_solvers", lambda: {"kissat": solver})
    monkeypatch.setattr(prove_sample, "find_drat_trim", lambda: checker)
    return tmp_path


def test_every_drawn_case_proved_is_green_and_the_draw_is_printed(tools, capsys):
    assert main(["--seed", "5", "--workers", "1"]) == 0
    out = capsys.readouterr().out
    cubes = sorted(draw(5, "small", dict.fromkeys(range(4), 1.0), 3)[0])
    assert "draw: seed 5, small, 3 of the 4 cases recorded with at most" in out
    assert f"s, of 4: {cubes}\n" in out
    assert "3 of 3 drawn cases proved, seed 5" in out


def test_one_case_with_a_solution_is_red(tools, capsys):
    cube = draw(5, "small", dict.fromkeys(range(4), 1.0), 3)[0][1]
    stub(tools, "solver", SOLVER.replace("('sat.cnf',)", f"('sat.cnf', 'small_{cube}.cnf')"))
    assert main(["--seed", "5", "--workers", "1"]) == 1
    out = capsys.readouterr().out
    assert f"FAIL small case {cube} " in out and "SATISFIABLE" in out
    assert "2 of 3 drawn cases proved" in out


@pytest.mark.parametrize("answer", [
    "print('s NOT VERIFIED'); sys.exit(1)",
    "print('s TIMEOUT'); sys.exit()",
    "sys.exit()",
])
def test_one_drawn_case_whose_proof_does_not_check_is_red(tools, capsys, answer):
    """The checker is honest in the self-check and refuses a single drawn case."""
    cube = draw(5, "small", dict.fromkeys(range(4), 1.0), 3)[0][1]
    refuse = f"if pathlib.Path(sys.argv[1]).name == 'small_{cube}.cnf': {answer}\n"
    stub(tools, "checker", "import pathlib\n" + refuse + CHECKER)
    assert main(["--seed", "5", "--workers", "1"]) == 1
    out = capsys.readouterr().out
    assert f"FAIL small case {cube} " in out and "the proof does not check" in out
    assert "2 of 3 drawn cases proved" in out


def test_solver_and_checker_are_given_the_drawn_case_and_nothing_else(tools):
    """What a case has to look like is worked out here: the base and one clause per bit."""
    for name, body, argument in (("solver", SOLVER, -2), ("checker", CHECKER, 1)):
        (tools / name).mkdir()
        stub(tools, name, f"import pathlib\ngiven = pathlib.Path(sys.argv[{argument}])\n"
             f"(pathlib.Path({str(tools / name)!r}) / given.name).write_bytes(given.read_bytes())\n"
             + body)
    assert main(["--seed", "5", "--workers", "1"]) == 0
    head, body = (tools / "base.cnf").read_text(encoding="ascii").split("\n", 1)
    p, cnf, variables, clauses = head.split()
    for cube in draw(5, "small", dict.fromkeys(range(4), 1.0), 3)[0]:
        first, second = (1 if cube % 2 else -1), (2 if cube >= 2 else -2)
        case = (f"{p} {cnf} {variables} {int(clauses) + 2}\n" + body
                + f"{first} 0\n{second} 0\n")
        for name in ("solver", "checker"):
            given = tools / name / f"small_{cube}.cnf"
            assert given.read_text(encoding="ascii") == case, (name, cube)


@pytest.mark.parametrize("seconds", [
    {},
    dict.fromkeys(range(4), prove_sample.LONGEST + 1.0),
    {0: 1.0, 1: prove_sample.LONGEST + 1.0},
])
def test_a_search_with_too_few_cases_to_draw_is_red(tools, capsys, monkeypatch, seconds):
    """The other search has enough: its proofs do not make up for the cases that are missing."""
    shutil.copytree(tools / "waves" / "small", tools / "waves" / "other")
    (tools / "waves" / "other" / "verdicts.jsonl").write_text(
        "".join(json.dumps({"cube": c, "wall_s": w}) + "\n" for c, w in seconds.items()))
    monkeypatch.setattr(prove_sample, "CASES", {"small": 3, "other": 2})
    assert main(["--seed", "5", "--workers", "1"]) == 1
    assert "FAIL other: 2 cases are to be drawn, there " in capsys.readouterr().out


def test_the_drawn_cases_of_every_search_are_proved(tools, capsys, monkeypatch):
    shutil.copytree(tools / "waves" / "small", tools / "waves" / "other")
    monkeypatch.setattr(prove_sample, "CASES", {"small": 3, "other": 2})
    assert main(["--seed", "5", "--workers", "1"]) == 0
    assert "5 of 5 drawn cases proved" in capsys.readouterr().out


def test_a_run_without_a_single_case_is_red(tools, monkeypatch):
    monkeypatch.setattr(prove_sample, "CASES", {})
    assert main(["--seed", "5"]) == 1


def test_a_formula_that_is_not_the_recorded_one_is_red(tools, capsys):
    path = tools / "waves" / "small" / "manifest.json"
    path.write_text(path.read_text().replace('"symmetry_break": false', '"symmetry_break": true'))
    assert main(["--seed", "5"]) == 1
    assert "does not hash" in capsys.readouterr().out


def test_a_missing_tool_or_a_failed_self_check_is_red(tools, capsys, monkeypatch):
    stub(tools, "checker", "print('s VERIFIED')")
    assert main(["--seed", "5"]) == 1
    assert "FAIL self-check: a proof cut in half was accepted" in capsys.readouterr().out
    monkeypatch.setattr(prove_sample, "find_drat_trim", lambda: None)
    assert main(["--seed", "5"]) == 2
