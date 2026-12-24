"""The README may state exactly the values and the evidence level the gate checks."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
CLAIMS = json.loads((ROOT / "claims/CLAIMS.json").read_text(encoding="utf-8"))["claims"]


def test_the_readme_states_the_claimed_values_and_no_others():
    sign = {"exact": "=", "lower_bound": ">="}
    claimed = {(str(c["k"]), str(c["l"]), sign[c["kind"]], str(c["value"])) for c in CLAIMS}
    assert set(re.findall(r"N\((\d+),(\d+)\) (=|>=) (\d+)", README)) == claimed


def test_the_readme_states_the_evidence_level_of_the_headline_claim():
    (level,) = re.findall(r"`N\(17,2\) = 274` is on record at evidence level `([a-z-]+)`", README)
    (claim,) = [c for c in CLAIMS if c["id"] == "N17_2_exact_274"]
    assert level == claim["evidence_level"]
