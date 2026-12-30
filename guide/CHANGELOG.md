# Changelog

Every statements version after `statements-v1` records here whether it tightens or weakens the statements, and so does every change in between to a file the statements check covers: `lean/JSG/Defs.lean`, `lean/JSG/Statements.lean`, their project imports, `lean/lean-toolchain`, `lean/lake-manifest.json` and `lean/lakefile.toml`, so Lean and Mathlib upgrades count too. A weakening also needs a signed decision (`guide/decisions/RAILS.md`).

## statements-v7

Tightens: it only adds a statement. `windowGrade_spec`, which says exactly when a window's verdict accepts, and the one definition it needs, `Fits`, go in a new section 18 of `lean/JSG/Defs.lean` and `lean/JSG/Statements.lean` (QUEUE.md, Q18). No `statements-v1`–`v6` definition or statement changes, so the 39 proofs stand as they are. Its proof is in `lean/JSG/Proofs/Milestone5.lean`, committed after the tagged commit, in the same PR.

## statements-v6

Tightens: it only adds a statement. `narrows_unknown`, that every grade narrows the grade that is unknown on every axis, goes in a new section 17 of `lean/JSG/Statements.lean`. It uses no new definition, so `lean/JSG/Defs.lean` doesn't change (QUEUE.md, Q17). It's the gamers' candidate 1 (STATEMENTS_REVIEW.md, the gamers section), and it pins the unknown, which no statement had done since Q4. No `statements-v1`–`v5` statement changes, so the 38 proofs stand as they are. Its proof is in `lean/JSG/Proofs/Milestone5.lean`, committed after the tagged commit, in the same PR.

## statements-v5

Tightens: it only adds statements. Four theorems for Milestone 5's candidates C, D and G, and the four definitions they use, go in a new section 16 of `lean/JSG/Defs.lean` and `lean/JSG/Statements.lean` ([guide/ROADMAP.md, Milestone 5](https://github.com/marleymcwilliams/LibSpec/blob/statements-v5/guide/ROADMAP.md#milestone-5-the-cores-gap-statements); QUEUE.md, Q16). No `statements-v1`–`v4` definition or statement changes, so the 34 proofs of Milestones 1–4 stand as they are. Milestone 5 proved the four (#127).

- **C, what an accept means:** `accept_bounds_truth`, on floors and budgets alike. Its hypotheses are that each stage's grade encloses its true values (`Encloses`), and that true values compose no worse than `combine` assumes (`ComposesNoWorse`).
- **D, the information order** (`Narrows`): `combine_respects_narrowing` and `narrowing_keeps_accept`, a theorem for each half, since their hypotheses differ.
- **G, definite rejection:** `definitelyFails_spec`, an iff for `DefinitelyFails`.

## statements-v4

Tightens: it only adds statements. Executable twins of the core's definitions, each with a theorem that it agrees with its frozen definition, go in a new section 15 of `lean/JSG/Defs.lean` and `lean/JSG/Statements.lean` (guide/EXECUTABLE_GATE.md §1; QUEUE.md, Q11 and Q15). The twins compute in `WithTop ℚ≥0`. No `statements-v1`–`v3` definition or statement changes, so the 26 proofs of Milestones 1–3 stand as they are.

- **Graded values:** `xknown_agrees`, `xunknown_agrees`.
- **Combining:** `xcombine_agrees`, which covers `seqComp` and `parComp` too, since core v2 makes both `combine`.
- **Verdicts:** `xverdict_agrees`, `xleaseVerdict_agrees`, and the width the second reads, `xwidth_agrees`.
- **Residual threading:** `xresidual_agrees`, `xthreads_agrees`.

The obligation and Loader twins wait for a later version (QUEUE.md, Q11).

## statements-v3

Tightens: it only adds statements. Three theorems for Milestone 3, the analysis layer, and the definitions they use, go in new sections 12–14 of `lean/JSG/Defs.lean` and `lean/JSG/Statements.lean`. No `statements-v1` or `statements-v2` definition or statement changes, so the 22 proofs of Milestones 1 and 2 stand as they are.

- **CVaR tail to level** (PDE Lemma 9.1, C₀ = 1): `cvar_tail_to_level`.
- **The local KL–Fisher bound** (JSG I, Theorem 2), in whitened coordinates (QUEUE.md, Q9): `kl_fisher_local`.
- **The DRO envelope identity** (JSG II, ρ-sensitivity), for any dual of the form ηρ + g(η), with η the multiplier (QUEUE.md, Q10): `dro_envelope`.

Milestone 3's fourth theorem, `dwell_lower_bound`, is frozen in `statements-v1`. The geometry-scaled Jacobi frontier defect is left out (QUEUE.md, Q8).

## statements-v2

Tightens: it only adds statements. Seven theorems for Milestone 2, and the definitions they use, go in new sections 8–11 of `lean/JSG/Defs.lean` and `lean/JSG/Statements.lean`. No `statements-v1` definition or statement changes, so the eight Milestone 1 proofs stand as they are.

- **Leases** (PDE I4b): `lease_sound`, `lease_complete`.
- **Typed obligations** (JSG V §3), with a ticket for each of a window's stages, issued at boot, so a window passes only once every stage has run: `pass_sound`, `pass_complete`.
- **A concrete Loader** whose invariant is L1–L10, SCp3's ten baseline checks, and which runs each stage once, on its ticket: `LoaderStep.inv_step`, `LoaderStep.progress`.
- **Residual threading** through any number of stages, an overspent stage included: `threads_spec` (QUEUE.md, Q5).

## statements-v1

First freeze: core v2, 16 theorems.
