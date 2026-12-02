# Ideas parking lot

New ideas land here, never in the current milestone (stop rule 2).

- openai/math (Oct 2026): reference for Phase 6 Comparator configs and the challenge/solution layout; its formalization.yaml is a model for a machine-readable layer map that CI could check. Certificate-style results are relevant to the Certificates option. Anything borrowed enters the layer map as "statement unreviewed".

## Found while drafting statements-v2

- **SCp3's dwell counter is circular.** Definition 4.1 makes the dwell counter r4 a component of the rank r, then sets r4 by comparing r′ with r: "r′ ◁lex r ⇒ r4′ := Tmax and r′ = r ⇒ r4′ := max{0, r4 − 1}". With the other four components unchanged and r4 > 0, the decrement itself makes r′ ◁lex r, which resets r4 to Tmax. So the window never closes, or the law is undefined. A candidate for the master guide's known-defects table. v2's Loader measures progress by what is pending instead, stage tickets included (`LoaderStep.progress`).
- **JSG V's overrides block every window.** OverrideActive is Global-scoped and leaves Σ only on expiry or revocation (§3, Overrides), and a window passes only if Σ_final = ∅. So unless a window's Σ leaves Global obligations out, no window passes while an override is active. `Passes` takes the obligations a window carries in as `carried`, so whoever builds that multiset decides. A question for the version that states overrides.
- **No accept rule or halt certificate yet.** Core object 3 says a halt with rejection carries the remaining obligations and the axes still unknown as its certificate. v2's `LoaderStep` has neither T-Accept nor a halt. A later version could state that a Loader run from `bootState` that reaches a state with no enabled step either passes (`Passes`) or carries what is still pending as the certificate.
- **Stage order isn't enforced.** `LoaderStep` runs any stage whose ticket is pending, in any order, while JSG V's pipeline runs EF → DRO → PR → CBF → Ω. The order still shows through authorities: a stage that runs too early leaves the obligations it should discharge pending, and the window fails. A later version can add an order as a step relation contained in `LoaderStep`. Both Loader theorems carry over to it unchanged.
- **SirusSC's pipeline can skip guards silently.** `run_pipeline` loops over `zip(guards, inputs)` ([`archive/SirusSC/specchain/loader/loader.py`](https://github.com/marleymcwilliams/LibSpec/blob/v1.1/archive/SirusSC/specchain/loader/loader.py), line 415), so with fewer inputs than guards the rest never run, and nothing halts. This is a ready-made must-fail control for any executable Loader.

## Found while drafting statements-v3

- **A sharper KL–Fisher constant.** The proof gives 1 ± ε/2 to first order. A ray along which ψ'' falls linearly shows the best first-order constant is ε/3, where JSG I's remark claims ε is sharp. A later version could state the sharper form.
- **Strong duality for the KL-DRO.** Weak duality follows from `llr_tilted_right`: E\_Q[ℓ] − η KL(Q‖P) ≤ η log E\_P[e^{ℓ/η}]. Attainment needs the tilted measure P^{ℓ/η\*} to have KL exactly ρ. With both, the envelope identity would hold for the worst-case risk itself, not just its dual (QUEUE.md, Q10).
- **Defining the Jacobi defect.** A statement first needs Δ\_fr defined, say as the jump of the Schouten–Nijenhuis bracket across Σ, and a bound whose terms have the same units. For example, ‖∇S‖∞ could carry a factor of r\_tube (QUEUE.md, Q8).
- **`hint` could go.** It follows from `kl_fisher_local`'s other hypotheses, through a domain argument: the natural parameter space is convex, and ψ jumps at its boundary. A later version could drop it at the cost of that argument.
- **jsg-lab's DRO is loss-free.** `DRO.step` ([`archive/Reach/jsg-lab/src/jsg/dro/soft_transport.py`](https://github.com/marleymcwilliams/LibSpec/blob/v1.1/archive/Reach/jsg-lab/src/jsg/dro/soft_transport.py)) takes η\* from a soft-transport cost that never reads the loss, and never computes the dual value. It's a ready-made must-fail control for any executable envelope check.
- **Hypothesis counterexamples in Lean.** STATEMENTS_REVIEW gives a counterexample for each v3 hypothesis in prose. The DRO ones (S = {1, 2}) are cheap to prove, and would make the review's claims checked ones.

## Found while drafting statements-v4

- **`decide +kernel` for the pilot.** It evaluates the twins' rational arithmetic, where plain `decide` stops at `Rat.add` and `Rat.sub`, which Lean marks irreducible. The pilot's must-pass and must-fail proofs could use it throughout. It is kernel evaluation, not native.
- **`deriving Fintype` failed** on a seven-constructor enum under Mathlib v4.34.1: the derived `Finset` was built from `Axis.enumList_nodup`, whose type didn't match. The pilot's axis type needs a hand-written instance such as `Fintype.ofList`. Worth reporting upstream with a minimal example.
- **A Mathlib lemma.** There is no truncated-subtraction cast from ℚ≥0 to ℝ≥0, since `NNRat.cast_sub` needs a `DivisionRing`. Milestone 4's helper could go upstream.
- **SirusSC's π.** Rule 1 of the SIRUS spec's §1.4 says composition over Q′ must commute with its projection π, the shape of `xcombine_agrees`. Read with ⊥ as the unknown, π could be the first differential test's map from SirusSC's carriers to the twins.

## Found while building the harness

- **A kill matrix.** For each executable mutant, record which vectors catch it and in which part of the corpus. That shows which part does the work, and whether the random part catches anything the exhaustive part misses.
- **Floats with thirds.** The SirusSC adapter agrees with the model because every corpus value is dyadic, so Python's floats are exact on it. Random vectors with thirds would show a float implementation's rounding as disagreements outside any model.
- **jsg-lab.** Its checks overlap little with the twinned definitions, since it has no combine or verdict. An adapter waits for the obligation and Loader twins.
- **`Fin n` grades.** The harness reads a grade of n axes as one over `Fin n`, which sidesteps the `deriving Fintype` failure noted under statements-v4.

## Found while running the pilot

- **Reruns without rebuilding.** Almost all of a Comparator run is building the release from source. A build cache made inside the sandbox from the untrusted job's sources would make reruns cheap. But Comparator's README allows a prebuilt `.lake` only if it was obtained "without compromising your checking environment", so the cache would need its own trusted path.

## Found while scaling the pilot

- **Faster lookups for the kernel.** The generated data are lists, so looking up a manuscript walks the list to it, and looking up all 724 took 29 s of kernel time. `CatalogueCalibration` avoids that by checking each list once. A balanced tree would keep a proof about each manuscript cheap at ten times the size too.
- **The dependencies' import graphs.** The shard estimate leaves out PrimeNumberTheoremAnd and the release's other packages. Their imports, read from the untrusted job's sources, would complete it.
- **A build-cost model that fits.** For family 189 the estimates by source size and by module count differ by a factor of 30 to 100. Timing the five largest families, then fitting build time to both measures, would replace the ranges with a single estimate.
- **Two claims of one result.** OpenAI's "The Exponential Time Hypothesis is False" and Anthropic's 3-SAT paper claim the same refutation, both found on October 16. The gate grades each on its own. Whether `novelty` should see the other is a question for when that axis has a source.

## Found while deciding what the model is for

- **Proof analytics.** A possible later study: statistics over a body of formal proofs, here what AI-generated formal proofs rely on. That means which Mathlib areas, which shared lemmas, how much automation, and which definitions of their own. It isn't part of Phase 9's core. The term is "proof analytics", not "proof mining", which in logic names Kohlenbach's program for extracting bounds from proofs.
- **The trust model carries over to open-problem research.** The search itself needn't be trusted, under the same four rules:
  - the untrusted search emits certificates, and a small checker proved in Lean checks them;
  - the claim and its encoding are stated and reviewed before the search starts;
  - runs are pinned, hashed and logged;
  - anything not certified stays unknown.

  Busy Beaver is an example only, and these are leads, not checked by this repo. As Marley's second reviewer read them on 2026-11-12, through a fetch agent, from <https://wiki.bbchallenge.org/wiki/BB(6)> and <https://arxiv.org/abs/2509.12337>: BB(6) is blocked by Collatz-like problems such as Antihydra, not by compute; compute shrinks the list of undecided machines; and bbchallenge verifies its decisions in Rocq.

## Found while drafting statements-v5

- **C over a window and over the pilot's closure.** `accept_bounds_truth` combines two grades once. Its proof shows that the combined upper end bounds the composite's true value, and that extends to a window's fold by induction, with `ComposesNoWorse` at each step. The pilot's closure also masks what carries (Q14), so a version for it needs a hypothesis about the masking: that a doubt the rule drops, past a complete formalization, is one the manuscript's own record has settled.
- **G on the twins, tied to the report.** `Release.why` gives `.evidence` when an axis's own lower end is above θ, and `.unknown` when only its upper end is. A theorem that a report with an `.evidence` axis means the twin grade fails definitely, through `xcombine_agrees`, `xverdict_agrees` and `definitelyFails_spec`, would make the report's two words claims that Lean checks.
- **`dropCombine` as an executable mutant.** The harness's mutants in `lean/JSG/Harness/Mutants.lean` include `absorbCombine`, where ⊥ absorbs, but not an unknown stage that drops out. A twin of `dropCombine` there would show whether the differential corpus catches it too.

## Found while checking the statements against their claims

- **Sharper witnesses.** A few witnesses hold where their mutant holds too: `residual_spec`'s subtracts 0, `charge_append`'s two jumps have the same sign, and `LoaderStep.inv_step`'s step adds no round-off, by a stage that may write every axis. Each meets CLAUDE.md's rule, an instance where its theorem holds. Taking the mutant's counterexample as the witness's instance, as several of v4's witnesses do, would show each theorem holding where its mutant fails.
- **A challenge that permits fewer axioms.** `ChallengeFacts.exact` passes a challenge only if it permits exactly the three axioms. So one that permits fewer, a stricter challenge, gets [1, 1], and its report says it permits "an axiom beyond the three". All 418 of openai/math's challenges permit exactly the three, so this waits for the first that doesn't.

## Found while red-teaming the checks

- **Checks the build can't reach.** CI builds LibSpec's Lean on the runner that then checks it, and a build can run code, through `run_cmd`, `#eval` or `initialize`, that rewrites the checks after it. Review is what stops that now. A build inside the full-strength run's sandbox couldn't reach the scripts or tools, though it could still write its own outputs.
- **Stricter harness input.** `Gate.lean report` ignores keys it doesn't know, so a misspelled `leases` leaves every lease at ∞; it accepts a grade with no axes; and `diff` gives a vector's missing thresholds and leases ∞. Refusing all three would make a typo an error, not an acceptance.
- **Answers, not only disagreements.** `diff --expect sirus` checks where SirusSC disagrees with the oracle, not what it answers, so on a `combine` vector any wrong answer passes. Comparing answers with the model's would catch that.
- **Open definitions in the reports.** `openDefinitions` stops at `catalogue.json`, so ElementaryPositivity's report doesn't say its witness is the solution's. Carrying it into the Lean data, the reports and the reading lists would tell each reader.

## Certificates

- Reach's `check_positive_real` ([`archive/Reach/jsg-lab/src/jsg/control/pr_checks.py`](https://github.com/marleymcwilliams/LibSpec/blob/v1.1/archive/Reach/jsg-lab/src/jsg/control/pr_checks.py)) reports positive realness without a certificate in two ways. It returns PR whenever the KYP LMI solve ends `optimal_inaccurate` (`if prob.status in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE): return True, float(eps_min)`, lines 40–41), reporting the requested `eps_min` as the margin; an inaccurate solve is not a witness. Otherwise, even when the solver reports the LMI infeasible, it falls back to a 256-point frequency grid on the band (`margin = _phase_grid_margin(sys, band)`, then `return bool(margin >= eps_min), …`, lines 43–44), and a grid samples finitely many frequencies. An exact-rational checker in Lean, the Certificates option, should reject both: a ready-made negative control. Its test asserts only `ok in (True, False)`.
