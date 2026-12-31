"""Draw recorded cases by chance and prove them, so that the solver is not believed for them.

    python tools/prove_sample.py --seed 52340000001

The two waves behind N(17,2) = 274 are 20,480 cases, each on record as return code 20 and
nothing more. This tool takes some of them, solves them again with kissat, this time with a
DRAT proof, and has drat-trim read the proof. Only a refutation that drat-trim verified counts.
A solution, a time-out, a crash, a proof that does not check: each of them fails the run.

The instance is not taken from anywhere: the base formula is generated again and has to hash to
what the manifest records, and the case follows from the split alone.

**The draw.** Case c of wave w has the rank sha256("SEED w c"), and the lowest ranks are drawn.
The seed is printed, so anyone can repeat a draw in any language. CI takes the number of its own
run, which nobody chooses, and which stays the same when a failed run is started again: a
failure cannot be rolled away.

Before the draw the tool shows that it can refuse: a formula with a solution and a proof that
was cut in half have to fail, N(5,2) = 22 has to pass.

kissat is found through NK2_SOLVER_DIR or PATH, drat-trim through NK2_DRAT_TRIM_DIR or PATH.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

if __package__ in (None, ""):  # allow `python tools/prove_sample.py` from a clean checkout
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gate.verify_all import checker_verified, find_drat_trim  # noqa: E402
from nk2.cubes import write_cube_cnf  # noqa: E402
from nk2.solve import (  # noqa: E402
    SAT,
    Instance,
    SolverIntegrityError,
    build_instance,
    find_solvers,
    solve,
)

WAVES = Path(__file__).resolve().parent.parent / "evidence" / "waves"

# How many cases a run draws from each wave.
CASES = {"wave274tot": 4, "wave274": 2}
# A case that took longer than this when it was recorded is never drawn, in seconds. The checker
# is the slow part: for a case of 86 s it read a proof of 106 MB for 801 s (31 Dec 2026).
LONGEST = 300
# Seconds for the solver and again for the checker. Reaching it is a failure, not a skip.
TIMEOUT = 2700

Command = str | Sequence[str]


def draw(seed: int, wave: str, seconds: dict[int, float], count: int) -> tuple[list[int], int]:
    """The cases drawn, and how many there were to draw from."""
    pool = [cube for cube, wall in seconds.items() if wall <= LONGEST]
    pool.sort(key=lambda cube: hashlib.sha256(f"{seed} {wave} {cube}".encode()).digest())
    return pool[:count], len(pool)


def refute(instance: Instance, solver: Command, proof: Path) -> str | None:
    """Write a proof that ``instance`` has no solution; None, or why there is none."""
    try:
        log = solve(instance, solver, TIMEOUT, proof=proof, root=proof.parent)
    except SolverIntegrityError as exc:
        return str(exc)
    if log.verdict == SAT:
        return "SATISFIABLE: this case has a solution"
    if log.timed_out:
        return f"no verdict after {TIMEOUT} s"
    if log.rc != 20:
        return f"no verdict: the solver ended with return code {log.rc}"
    return None if proof.is_file() else "the solver wrote no proof"


def check(cnf: Path, proof: Path, checker: Command) -> str | None:
    """Have the checker read the proof; None if it verified it, or what happened instead."""
    prefix = [checker] if isinstance(checker, str) else list(checker)
    try:
        done = subprocess.run(
            [*prefix, str(cnf), str(proof), "-t", str(TIMEOUT)],
            capture_output=True, text=True, timeout=TIMEOUT + 60, check=False,
        )
    except subprocess.TimeoutExpired:
        return f"the proof was not checked after {TIMEOUT} s"
    if checker_verified(done):
        return None
    status = [line for line in done.stdout.splitlines() if line.startswith("s ")]
    return f"the proof does not check: {status or 'no status line'}, return code {done.returncode}"


def self_check(solver: Command, checker: Command, work: Path) -> list[str]:
    """What this tool accepts or refuses wrongly on small formulas with known answers."""
    proof = work / "small.drat"
    unsat = build_instance(22, 5, 2, "totalizer", work / "unsat.cnf")
    refused = refute(unsat, solver, proof) or check(unsat.path, proof, checker)
    if refused:
        return [f"N(5,2) = 22 was not proved: {refused}"]
    problems = []
    lines = proof.read_bytes().splitlines(keepends=True)
    proof.write_bytes(b"".join(lines[: len(lines) // 2]))
    if check(unsat.path, proof, checker) is None:
        problems.append("a proof cut in half was accepted")
    sat = build_instance(21, 5, 2, "totalizer", work / "sat.cnf")
    if refute(sat, solver, work / "none.drat") is None:
        problems.append("a formula with a solution was accepted as refuted")
    return problems


def prove(
    base: Path, manifest: dict, cube: int, solver: Command, checker: Command
) -> tuple[str | None, str]:
    """Prove one case of the formula ``base``; what went wrong if anything, and the times."""
    cnf = base.with_name(f"{base.stem}_{cube}.cnf")
    proof = cnf.with_suffix(".drat")
    try:
        written = write_cube_cnf(base, manifest["split_vars"], cube, cnf)
        instance = Instance(
            cnf, str(written["sha256"]), int(written["n_vars"]), int(written["n_clauses"]),
            manifest["N"], manifest["k"], manifest["l"], manifest["encoder"],
            manifest["symmetry_break"],
        )
        start = time.monotonic()
        wrong = refute(instance, solver, proof)
        solved = time.monotonic()
        size = proof.stat().st_size / 1e6 if proof.is_file() else 0
        wrong = wrong or check(cnf, proof, checker)
        checked = time.monotonic()
        return wrong, (f"solved in {solved - start:.0f} s, proof {size:.0f} MB, "
                       f"checked in {checked - solved:.0f} s")
    finally:
        cnf.unlink(missing_ok=True)
        proof.unlink(missing_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--seed", type=int, required=True, help="any whole number; it is printed")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)

    solver, checker = find_solvers().get("kissat"), find_drat_trim()
    if not solver or not checker:
        print(f"FAIL kissat: {solver}, drat-trim: {checker}; both are needed")
        return 2

    failures = 0
    with tempfile.TemporaryDirectory(prefix="nk2prove-") as folder:
        work = Path(folder)
        problems = self_check(solver, checker, work)
        for problem in problems:
            print(f"FAIL self-check: {problem}")
        if problems:
            return 1
        print("self-check: a formula with a solution and a proof cut in half are refused")

        jobs = []
        for wave, count in CASES.items():
            manifest = json.loads((WAVES / wave / "manifest.json").read_text(encoding="ascii"))
            lines = (WAVES / wave / "verdicts.jsonl").read_text(encoding="ascii").splitlines()
            seconds = {v["cube"]: v["wall_s"] for v in map(json.loads, lines)}
            base = build_instance(
                manifest["N"], manifest["k"], manifest["l"], manifest["encoder"],
                work / f"{wave}.cnf", symmetry_break=manifest["symmetry_break"],
            )
            if base.sha256 != manifest["base"]["sha256"]:
                print(f"FAIL {wave}: the formula does not hash to what the manifest records")
                return 1
            cubes, pool = draw(args.seed, wave, seconds, count)
            print(f"draw: seed {args.seed}, {wave}, {len(cubes)} of the {pool} cases recorded "
                  f"with at most {LONGEST} s, of {len(seconds)}: {sorted(cubes)}", flush=True)
            if len(cubes) < count:
                print(f"FAIL {wave}: {count} cases are to be drawn, there are {pool}")
                return 1
            jobs += [(seconds[cube], wave, base.path, manifest, cube) for cube in cubes]

        jobs.sort(key=lambda job: -job[0])  # the longest first, so that no core waits at the end
        with ThreadPoolExecutor(args.workers) as workers:
            running = {
                workers.submit(prove, base, manifest, cube, solver, checker): (wall, wave, cube)
                for wall, wave, base, manifest, cube in jobs
            }
            for result in as_completed(running):  # each line at once: a run cut off still tells
                wall, wave, cube = running[result]
                wrong, times = result.result()
                failures += wrong is not None
                print(f"{'FAIL' if wrong else 'proved'} {wave} case {cube} "
                      f"(recorded: {wall:.0f} s; {times}) {wrong or ''}".rstrip(), flush=True)
    print(f"{len(jobs) - failures} of {len(jobs)} drawn cases proved, seed {args.seed}")
    return 1 if failures or not jobs else 0


if __name__ == "__main__":
    raise SystemExit(main())
