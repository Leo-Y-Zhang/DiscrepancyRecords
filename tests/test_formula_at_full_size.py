"""The two formulas behind N(17,2) = 274, compared with the definition at full size.

Every other comparison stops at k = 6 and N = 12, and both encoders take their
progressions from ``nk2.aps`` and their threshold from ``nk2.spec``. One mistake
there at k = 17 would make both waves answer the same wrong question. So this
file uses neither: it lists the progressions from their end points and takes the
condition ``|sum| < l`` as it is written in the README.
"""

import json
from collections import defaultdict
from pathlib import Path

import pytest
from pysat.solvers import Solver

from nk2 import encode_seqcount, encode_totalizer

ROOT = Path(__file__).resolve().parent.parent
ENCODERS = {m.NAME: m for m in (encode_seqcount, encode_totalizer)}


def progressions(n, k):
    """Every k-term progression inside 1..n, from its first and last term."""
    return {
        tuple(range(first, last + 1, (last - first) // (k - 1)))
        for first in range(1, n + 1)
        for last in range(first + k - 1, n + 1)
        if (last - first) % (k - 1) == 0
    }


def test_the_witness_avoids_when_the_progressions_are_listed_independently():
    lines = (ROOT / "evidence/witnesses/k17_l2_N273.txt").read_text(encoding="ascii").split("\n")
    (signs,) = [line for line in lines if line and set(line) <= {"+", "-"}]
    assert len(signs) == 273
    aps = progressions(273, 17)
    assert len(aps) == 2193
    assert {abs(sum(1 if signs[i - 1] == "+" else -1 for i in ap)) for ap in aps} == {1}


@pytest.mark.parametrize("wave", ["wave274tot", "wave274"])
def test_the_formula_that_was_refuted_says_what_the_definition_says(wave):
    manifest = json.loads((ROOT / "evidence/waves" / wave / "manifest.json").read_text())
    n, k, l = manifest["N"], manifest["k"], manifest["l"]
    assert (n, k, l, manifest["symmetry_break"]) == (274, 17, 2, True)
    n_vars, clauses = ENCODERS[manifest["encoder"]].build(n, k, l, symmetry_break=True)
    assert n_vars == manifest["base"]["n_vars"]
    aps = progressions(n, k)
    size, rest = divmod(n_vars - n, 2 * len(aps))
    assert rest == 0

    # Each clause belongs to one constraint, told apart by its own variables.
    blocks, count, loose = defaultdict(list), 0, []
    for clause in clauses:
        count += 1
        owners = {(abs(lit) - n - 1) // size for lit in clause if abs(lit) > n}
        if owners:
            (owner,) = owners
            blocks[owner].append(clause)
        else:
            loose.append(clause)
    assert count == manifest["base"]["n_clauses"]
    assert loose == [[1]]  # f and -f avoid together, so x_1 = +1 costs nothing

    # Renamed to 1..k and its own variables, every constraint is the same one,
    # and there is one for the plus signs and one for the minus signs of each
    # progression, of nothing else.
    shapes, seen = set(), []
    for owner, block in blocks.items():
        main = {lit for clause in block for lit in clause if abs(lit) <= n}
        cells = sorted({abs(lit) for lit in main})
        (sign,) = {1 if lit < 0 else -1 for lit in main}  # a counted literal is negated
        place = {cell: i for i, cell in enumerate(cells, start=1)}
        shift = n + owner * size - k
        shapes.add(tuple(
            tuple(
                (sign if lit > 0 else -sign) * place[abs(lit)] if abs(lit) <= n
                else lit - shift if lit > 0 else lit + shift
                for lit in clause
            )
            for clause in block
        ))
        seen.append((tuple(cells), sign))
    assert sorted(seen) == sorted((ap, sign) for ap in aps for sign in (1, -1))
    (shape,) = shapes

    # That one constraint, for every one of the 2^17 sign patterns.
    with Solver(name="minisat22", bootstrap_with=[list(clause) for clause in shape]) as solver:
        allows = [
            solver.solve(assumptions=[i + 1 if mask >> i & 1 else -i - 1 for i in range(k)])
            for mask in range(1 << k)
        ]
    full = (1 << k) - 1
    for mask in range(1 << k):
        total = 2 * mask.bit_count() - k
        assert (allows[mask] and allows[full ^ mask]) is (abs(total) < l), bin(mask)
