# Principles
Checked: 2026-12-31

## Product principles
- This repository asserts what `claims/CLAIMS.json` lists and nothing else: four claims, the strongest
  being N(17,2) = 274, each with the level of evidence it has reached.
- Anyone can check them with Python alone. `python gate/verify_all.py` needs no solver, and its exit code
  is the claim.
- It says what is missing. No proof was kept for N(17,2) = 274, so it stands at `unsat-dual`: two complete
  searches with different formulas, both on the word of the solver kissat.
- It credits the bound that was published before (at least 273) and claims no priority for it.
- It will not raise a claim to a level whose files are not here.

## Design principles
- Rebuild, do not remember. The gate builds each formula and each list of cases again and compares hashes;
  it never opens a stored list of cases: `gate/verify_all.py`, `nk2/cubes.py`.
- Two formulas that share as little as possible stand behind an exact value: `nk2/encode_totalizer.py`,
  `nk2/encode_seqcount.py`. They do share the list of progressions and the threshold (`nk2/aps.py`,
  `nk2/spec.py`), so a test compares both with the definition at full size.
- The checker of colourings never sees the threshold: `nk2/evaluator.py`, held by
  `tests/test_import_boundary.py`.
- A record belongs to one wave. Verdicts are read only from the folder the wave names, so one search
  cannot count twice: `gate/verify_all.py`.
- A line that cannot be read is a failure, not a line to skip: `gate/verify_all.py`.

## Threat model
Worth protecting: the value 274, which is in the OEIS under this repository's name. The danger is not a
thief but a mistake that looks like a proof: a wrong formula, a missing case, a record nobody computed.
Left out on purpose: `scratch/` is the machinery of the finished search, not evidence, and the gate
refuses any claim that points into it.

| What could go wrong | What stops it | Proof |
| :-- | :-- | :-- |
| Both searches answered the same wrong question, because the parts they share are wrong at k = 17 | Both formulas are compared with the definition at N = 274: every progression, and every one of the 2^17 sign patterns | `tests/test_formula_at_full_size.py::test_the_formula_that_was_refuted_says_what_the_definition_says` |
| The colouring of 1 to 273 does not avoid | The gate evaluates it, and a test does so again with its own list of progressions | `tests/test_formula_at_full_size.py::test_the_witness_avoids_when_the_progressions_are_listed_independently` |
| One of 16,384 cases never ran, or its line was cut off | All cases are derived again and each needs a verdict; an unreadable line fails | `tests/test_gate_waves.py::test_w3_jsonl_missing_cube_is_refused`, `tests/test_gate_waves.py::test_w3_jsonl_line_that_is_not_a_verdict_is_refused_not_skipped` |
| One search is counted as two | The second must have its own folder and another formula | `tests/test_gate_waves.py::test_confirming_wave_reading_the_primary_wave_verdicts_is_refused`, `tests/test_gate_waves.py::test_w6_confirmation_from_the_same_encoder_is_refused` |
| The gate itself accepts everything | It feeds itself a bad colouring on every run and fails if that passes | `tests/test_gate.py::test_gate_fails_on_its_own_when_the_evaluator_accepts_everything` |
| The README says more than the claims | Values and evidence level are compared | `tests/test_readme_matches_claims.py::test_the_readme_states_the_claimed_values_and_no_others` |
| The solver was wrong about a case, or a verdict was written without a run | Every week some cases drawn by chance are solved again with a DRAT proof, and drat-trim reads the proof: anything but a verified refutation is red, and so is a draw that comes out short. A spot check: 208 cases a year from 12,873 of the 16,384 in the first search and 104 from 1,574 of the 4,096 in the second, those recorded with at most five minutes | `tests/test_prove_sample.py::test_one_case_with_a_solution_is_red`, `tests/test_prove_sample.py::test_one_drawn_case_whose_proof_does_not_check_is_red`, `tests/test_prove_sample.py::test_solver_and_checker_are_given_the_drawn_case_and_nothing_else`, `tests/test_prove_sample.py::test_a_search_with_too_few_cases_to_draw_is_red`, `.github/workflows/weekly-proofs.yml` |
| The same in a case that was never drawn, or in a harder one, which never is | nothing yet: return code 20 is taken on trust, although the two searches use different formulas | OPEN: prove every case once on a machine of our own (1,500 solver hours, and several times that for the checker) |
