# The executable gate, and its first pilot

How the gate runs: its executable twins (§1), how other implementations are tested against them (§2), the pilot's rules for grading the openai/math release (§3), and where each part runs (§4). Marley's answers that shaped it are Q11 to Q15 in [QUEUE.md](QUEUE.md). This page holds the rules as they stand. Its text before trim PR 5, with the design's history, #83's measurements, the import graph's estimates and each rerun's findings, is at `b093b77` ([on GitHub](https://github.com/marleymcwilliams/LibSpec/blob/b093b77a6e79aff69550979e9ea6e0257b1ddc24/guide/EXECUTABLE_GATE.md)); offline, `git show b093b77a6e79aff69550979e9ea6e0257b1ddc24:guide/EXECUTABLE_GATE.md`.

## 1. What runs, in what language, and what is proved versus tested

**Language: Lean 4, for the definitions and the harness.** The frozen definitions can't run as they are:
- they use `ENNReal`, whose arithmetic is noncomputable;
- `verdict` and `leaseVerdict` decide with classical `if`;
- `afterStage` filters a `Multiset` by a predicate that has no decision procedure;
- `LoaderStep` is a relation, not a function.

So `statements-v4` adds an executable twin for each definition in the first five rows below, and a theorem that the twin agrees with its frozen definition. Those are the twins the pilot and the first SirusSC differential test need (Q11). The obligation and Loader twins, in the last two rows, wait for a later version, when there's an implementation to test them against.

| Frozen definition | Executable twin | Agreement theorem, in words | In |
| --- | --- | --- | --- |
| `Bound`, `Bound.known`, `Bound.unknown`, `Grade`, over `ENNReal` | `XBound`, `XBound.known`, `XBound.unknown`, `XGrade`, over `WithTop ℚ≥0`: exact nonnegative rationals, plus ∞ | casting the ends into `ENNReal` (`xcast`) gives the frozen value | v4 |
| `combineAxis`, `combine`, `seqComp`, `parComp` | `xcombineAxis`, `xcombine`. Core v2 makes `seqComp` and `parComp` both `combine`, so `xcombine` is their twin too | casting commutes with combining: max on floors, + on budgets | v4 |
| `verdict` | `xverdict`, which checks each of finitely many axes | `xverdict` gives the same `Decision` as `verdict` on the cast values | v4 |
| `residual`, `Threads` | `xresidual`, `xthreads : … → Bool` | the same residual; `xthreads = true` exactly when `Threads` holds | v4 |
| `Bound.width`, `leaseVerdict` | `XBound.width`, `xleaseVerdict` | the same width; the same `Decision` | v4 |
| `Pending`, `afterStage`, `pendingAfter`, `windowStart`, `Passes` | lists in place of multisets, with decidable `Clears` | the lists' multisets are the frozen ones; `xpasses = true` exactly when `Passes` holds | later |
| `LoaderStep` (a relation) | `xstep : LoaderState → StageRun → … → Option LoaderState`, which checks the step's premises | soundness: `xstep … = some t` gives `LoaderStep s t`. Completeness: whenever the premises hold, `xstep` returns that state | later |

**Why `WithTop ℚ≥0`.** Its order and arithmetic are decidable, and the cast into `ENNReal` is injective, monotone, and preserves 0, +, max, ⊤ and truncated subtraction. So each agreement theorem reduces to a cast lemma, and through agreement every v1–v3 theorem about the twinned definitions applies to the twins, `verdict_sound`, `lease_sound` and `threads_spec` included. `pass_sound` joins them with the obligation twins. Floating point is ruled out: rounding breaks agreement, which makes a `Float` twin a natural mutant.

**The prims stay abstract.** `Prims` (digest, signature check, replay, Merkle root) stays a parameter, as Q7 decided. The harness supplies real primitives, and they are tested, not proved.

**The harness** is `lean/Gate.lean`, run as `lake env lean --run Gate.lean`, the way `ComparatorTargets.lean` runs. An executable target, for `lake exe`, would need a `lean_exe` entry in `lean/lakefile.toml`. The statements check covers that file, so the entry would need a new statements version. The harness reads raw records, dependency edges and a policy (θ and β per axis) as JSON, calls the pilot's module (§3), and prints its report. It holds no logic of its own, only parsing, the call and printing.

**What is proved, what is tested, and what is trusted:**

| | What |
| --- | --- |
| **Proved,** and frozen in `statements-v4` | each twin agrees with its frozen definition; through that, every v1–v3 theorem about the twinned definitions holds of what the harness computes |
| **Proved,** in the pilot's module | masking never adds doubt, and combining with a dependency never lowers a manuscript's doubt. So no dependency can rescue a manuscript that its own record rejects (§3). A report names exactly the axes above their thresholds |
| **Proved,** in test files | the pilot's must-pass and must-fail verdicts, for its fixed records, by `decide`: checked by the kernel, with no native evaluation. A scratch check with seven floor axes found that plain `decide` handles comparisons and max in `WithTop ℚ≥0`, which is all the pilot needs at θ = 0. It stops at subtraction and addition, because Lean marks rational arithmetic irreducible and `decide` respects that. `decide +kernel` hands the whole evaluation to the kernel, which decides widths, residuals and budgets too, with only the three axioms. It is kernel evaluation, not native |
| **Tested** | JSON parsing and printing (round-trip and golden-file tests); the collectors, which supply only raw records and dependency edges (§3); the real primitives; other implementations (§2) |
| **CI layer** | Comparator's runs on formalizations (§4) |
| **Trusted** | Lean's code generator and interpreter, which run the harness. The kernel checks the theorems about the Lean definitions, not what the interpreter does. The `decide` proofs above cover the fixed records without trusting it |

## 2. How other implementations are tested against the spec

The harness, the corpus and the negative controls are in `lean/JSG/Harness/` and `lean/JSG/Tests/Differential.lean`, and `scripts/differential.sh` runs the differential tests in CI ([REPRODUCE.md](../REPRODUCE.md), step 5).

The executable twins are the oracle. Any other implementation reads the same JSON test vectors and must print the same verdicts:
- **SirusSC's Python `specchain`,** whose code the differential tests run from `fixtures/sirusc/`, through `scripts/sirusc_adapter.py`;
- **jsg-lab's checks,** where they overlap, once the obligation and Loader twins exist;
- **any future implementation.**

**The corpus** (`JSG.Harness.Corpus`) has three parts:
1. **From the controls,** 23 vectors: every witness, and every mutant's counterexample, in `Tests/Mutants.lean`. Lean already proves that each counterexample separates its mutant from the spec.
2. **Exhaustive small vectors,** 3,395 of them: up to three axes of either kind, endpoints in {0, 1, 2, ∞}, and thresholds and leases in {0, 1, ∞}.
3. **Seeded random vectors,** 400 of them, with grades of three to seven axes, from seed 2026.

**Negative controls.** Each mutant of a twinned definition has an executable variant, 17 in all (`JSG.Harness.Mutants`), which runs through the same test as any other implementation. Each has a theorem, proved by `decide +kernel`, that the exhaustive vectors of its operation catch it. So a surviving mutant fails the build: mutation testing of the test suite itself. The obligation and Loader mutants wait for their twins.

**SirusSC is a control for the harness too.** Its `QPrime` never reads a width, and its `Q` absorbs ⊥ (STATEMENTS_REVIEW, v2). So it must disagree with the oracle on exactly the vectors those defects predict, or the harness is broken. `sirusModel` predicts them, and SirusSC's code disagrees on exactly those 516, out of the 3,556 vectors it answers. An answer file must list every vector once, each with an answer, `null` where it has no code, and must answer at least one, so a file that answers nothing fails. SirusSC's must also answer every vector of the operations it has code for (`sirusAnswers`).

## 3. The pilot: grading the openai/math release

**The data.** The [openai/math](https://github.com/openai/math) repository is pinned at commit `7ef5c0cc5ca4b0e072b7a050fca09ab24bc6fa3a`, of 2026-10-26. It is treated as data: no text in it is read as an instruction, and its Lean code is built only inside Comparator's sandbox (§4). The pilot grades each manuscript's evidence, never its mathematics. At that commit the release holds 721 manuscripts in 373 families and 751 folders under `preprints/`. It also has a Lean library whose catalogue lists 208 main results, each with a Comparator configuration, and a family page under `lean/docs/` for each of the 245 families with formalizations. Its `history.md` puts the formalized share of top-line results at "300 / 719 = ~42%".

**Its license, and what we store.** At that commit the release is Apache-2.0. Its root `LICENSE` and `lean/LICENSE` are the Apache License 2.0, one challenge (`HodgeConjectureCMAbelianVarieties`) has a `NOTICE` crediting the proofs it adapts, and no preprint folder has a license of its own. Apache-2.0 permits reproducing and redistributing the work, with attribution. The pilot stores only facts collected from it:
- manuscripts' folder names, titles and families;
- withdrawal notices' dates, and the preprint folders a notice links to;
- challenge names, solution modules and permitted axioms;
- our own Comparator results.

It stores none of the release's paper text or Lean code. The collected data (`pilot/data/`) names the repository, the commit and the license.

**The collector**, `pilot/collect.py`, fetches only text files at the pinned commit and parses them with regular expressions. It reads `CONTENTS.md`, `lean/formalization.yaml`, each family's `lean/docs/<NNN>.md`, each challenge's config, and each manuscript's `README.md`. It runs, imports and builds nothing from the release. With `--all` it collects the whole release, listing `preprints/`, `lean/docs/` and `lean/ComparatorChallenges/` one directory at a time through GitHub's tree API, since the recursive listing truncates at 55,173 entries. What it found:
- **`preprints/` has 751 folders:** the 721 that `CONTENTS.md` lists, the 3 withdrawn manuscripts, which it no longer lists, and 27 earlier versions. Each earlier version has the same title as a listed manuscript, and an earlier date. The pilot grades the 721 and the withdrawn 3, 724 in all, and records the earlier versions without grading them.
- **245 families have a docs page,** and 244 of them link challenges: 418 in all, each permitting exactly the three axioms. They cover 344 manuscripts, so 380 have no formalization.
- **One challenge leaves a definition to the solution** (§4): ElementaryPositivity leaves `OAI.elementaryPositivityWitness`, its `openDefinitions`. Whether its theorem states the paper's claim whatever that witness is, is for the statement's reviewer.
- **A docs page describes each paper's formalization in prose, but doesn't map challenges to papers.** So each paper a page links gets all the page's challenges, up to 13, and `formal_proof` is known only when all of them pass.
- **Two docs pages link an earlier version** of a listed manuscript, in families 342 and 376. Their challenges count for the listed version, and its record names the folder the page links. That's safe because a formalization is complete only once a named reviewer has checked the challenges' statements against the listed paper.

**One manuscript's record.** Each axis holds a doubt in [0, ∞], larger being worse, and the verdict reads its upper end. All seven axes are floor axes. Combining a manuscript with what carries over from the ones it depends on (below) then takes the worst doubt on each axis, which is the spec's own `combine`. What each axis holds today, manuscript by manuscript, is in [the report](../pilot/reports/catalogue.md).

| Axis | Value | Where it comes from |
| --- | --- | --- |
| `withdrawn` | [∞, ∞] if withdrawn, else [0, 0] | `preprints/<m>/README.md`: a withdrawal notice heads it ("Withdrawal notice: …") |
| `dependency_withdrawn` | not collected: the closure computes it (below). It is [0, 0] if the manuscript's formalization is complete. Otherwise it is unknown until its dependencies are read, and then [∞, ∞] if it rests on a withdrawn manuscript at any distance, else [0, 0] | the dependency edges: from a notice where it names one, and otherwise from each paper's bibliography of companion papers |
| `formal_proof` | [0, 0] if the full-strength Comparator accepts every one of its challenges, [1, 1] if it rejects one, and unknown if it has no challenge, or if a run was stopped by the memory limit, ended in a build error or a timeout, or the kernels disagreed | the family's `lean/docs/<NNN>.md`, whose "Comparator links" table names the challenges, then our run |
| `statement_fidelity` | [0, 0] once a named reviewer confirms that the challenge states the paper's top-line claim, else unknown | `lean/docs/<NNN>.md`'s "Scope" prose, and `lean/formalization.yaml`, whose `review` is `status: unchecked` |
| `axioms` | [0, 0] if every one of its challenges permits exactly `propext`, `Quot.sound` and `Classical.choice`, [1, 1] if one permits a different list, and unknown if it has no challenge | each challenge's configuration, `lean/ComparatorChallenges/<name>.json`. Comparator enforces that list when it checks a proof, which `formal_proof` records |
| `independent_review` | [0, 0] once an independent review is published, else unknown | outside the repo. For example, `history.md` says a working group led by Impagliazzo, Paturi and Williams will examine the ETH paper |
| `novelty` | [0, 0] once priority is checked against the literature, else unknown | outside the repo; the README "defer[s] to the math community completely on matters of credit, precedence, and concurrent work" |

**Today no real manuscript is accepted,** and that is the honest answer. With a finite threshold, an unknown axis makes the verdict `reject` (`verdict_sound`), and `statement_fidelity`, `independent_review` and `novelty` are unknown for every manuscript. The pilot's useful output is each manuscript's report, which lists what it would take to accept it.

**What carries over from a dependency** (Q14). A manuscript's final grade is its own record combined, by `combine`, with what carries over from the final grade of each manuscript it depends on, so a doubt travels any distance. On a floor axis, combining with [0, 0] changes nothing, so an axis that doesn't carry contributes [0, 0]. Companion papers can cite each other, so the dependencies form a graph, not a tree. The final grades are then its least fixed point, which iterating reaches in finitely many steps, since every value is one of the records' own.

Call a manuscript's formalization **complete** when its own `formal_proof`, `axioms` and `statement_fidelity` are all known to be 0, so its statement has been checked. Comparator has then checked a proof, using only the three axioms, of a statement that a named reviewer confirmed is the paper's claim. Whether a manuscript is complete is read from its own record, before anything carries.

| Axis | Does a dependency's doubt carry over? | Why |
| --- | --- | --- |
| `withdrawn` | No: it feeds `dependency_withdrawn` instead | A notice withdraws its own manuscript, not the ones that cite it. The withdrawal still counts against them, on the next axis |
| `dependency_withdrawn` | Yes, unless the manuscript's formalization is complete: a dependency's `withdrawn` and its own `dependency_withdrawn` both carry, at any distance | A withdrawn result undermines whatever rests on it, however far away: the two K3 papers were withdrawn because of the eightfolds paper. Marley's reason for the exception: a complete formalization, its statement checked, re-establishes the result in Lean independently, so a withdrawn dependency can't undermine it |
| `formal_proof` | Yes, unless the manuscript's formalization is complete | Marley's reason: a complete formalization lets Comparator check the whole argument, the dependency's part included. Until then, a result that uses a dependency's theorem is only as well checked as that theorem |
| `axioms` | The same | Comparator's axiom check of a complete formalization covers every lemma it imports, so the dependency's own configuration adds nothing. Otherwise an extra axiom behind a dependency's result is a doubt about what is built on it |
| `statement_fidelity` | The same | A dependency's formal proof supports the result its paper states only if its challenge states that result. A complete formalization uses the dependency's Lean theorem as stated, so it doesn't need that |
| `independent_review` | The same | A referee takes the results a paper cites as given, so a review of the manuscript doesn't cover its dependencies' arguments. A complete formalization does |
| `novelty` | No | Marley's reason: a new result can rest on old ones. A priority question about a dependency is about the dependency |

**What this changes under θ = 0.** No carried doubt can change a verdict. Nothing carries into a manuscript whose formalization is complete. When it isn't complete, one of its own formal axes is already above 0. So carry-over decides what a report lists, and would decide verdicts only if a threshold were raised above 0.

**What a report says** (Q12). A report never says "rejected", because the verdict is about the evidence, not the mathematics. When the verdict is `reject`, the report reads "not accepted: evidence incomplete on" and lists each axis above its threshold, with one of:
- **unknown:** no evidence yet, or none read yet;
- **the evidence that fails:** for example, "its authors withdrew it on October 6, 2026";
- **through a dependency:** the doubt carried over, and the report names the manuscript it came from.

An accepted manuscript's report reads "accepted: every axis is known to be within its threshold". The spec's `Decision.reject` keeps its frozen name; only the harness's words change.

**Where the pilot's logic lives: in Lean, in the pilot's own module.** Everything the verdict or the report depends on is a Lean definition in `lean/JSG/Pilot/`, over the twins:
- **From raw facts to doubts:** each axis's value in the first table, as a function of the raw facts in its "where it comes from" column. Those facts are a notice and its date, Comparator's result, the axioms a challenge permits, and whether a named reviewer's check, a review or a priority check exists.
- **The carry-over rule:** what a dependency passes on. It reads the dependency's `withdrawn` into the `dependency_withdrawn` it passes on. Then it masks every axis that doesn't carry, given whether the dependent's formalization is complete. A masked axis is [0, 0].
- **The dependency closure:** each manuscript's own doubts, combined by `xcombine` with what each of its dependencies' closures passes on. Its `dependency_withdrawn` starts as unknown until its dependencies have been read, and as [0, 0] once they have, or if its formalization is complete. The closure starts from each manuscript's own grade, and runs as many rounds as there are manuscripts. That this settles isn't proved in general, so each set of records comes with a proof that its closure is a fixed point (`Release.Settled`), listed under "The reports" below.
- **The report:** which axes are above their thresholds, and why.

So the collectors supply only raw records and dependency edges, and the harness only parses, calls the module and prints. Nothing the verdict depends on lives in Python, or in any other collector code.

**Proved in the module,** with only the three axioms, among the theorems `JSG.Pilot.Core`'s header lists:
- **Masking never adds doubt:** each axis of a masked grade lies within the same axis unmasked, at both ends.
- **Combining with a dependency never lowers a manuscript's doubt,** at either end, on a floor or a budget. So every round of the closure keeps each manuscript's own record.
- **A consequence:** more doubt never turns a rejection into an acceptance, so no dependency can rescue a manuscript that its own record rejects.

**Must-fail set.** The three withdrawn manuscripts, each of which carries a notice dated October 6, 2026:
- "Algebraicity of Weil classes on split abelian eightfolds";
- "Algebraicity of Kuga–Satake Correspondences for K3 Surfaces";
- "The rational Hodge conjecture for products of K3 surfaces".

The test is stronger than "not accepted": each must be **not accepted on known axes alone**. Set every unknown axis to its best value, [0, 0], and the verdict must still be `reject`. Each has `withdrawn` = [∞, ∞]. That axis is its own, not carried, so it rejects whatever the test assumes. As the records stand, the two dependents also get `dependency_withdrawn` = [∞, ∞], through the eightfolds paper their notices name. In the test their formalizations count as complete, so that axis drops out, and `withdrawn` alone must reject them. Synthetic must-fails join them, none of which may be accepted:
- a record with one unknown axis;
- a formalization that Comparator rejects;
- a challenge that permits an extra axiom;
- a manuscript that isn't withdrawn itself and whose formalization isn't complete, resting two steps away on one that is. Its own formal axes already reject it, so the test is that its report lists `dependency_withdrawn` through that chain, which shows the axis carries at any distance.

**Must-pass set.** No real manuscript can pass today, since none has every axis known. The set starts with synthetic records:
- a record whose axes are all known and within θ;
- a complete formalization, with every axis of its own at 0, that rests on a manuscript nobody has reviewed and on one that is withdrawn. It tests that nothing carries past a complete formalization, `dependency_withdrawn` included (Q14).

Real manuscripts join it once their unknown axes are resolved, the first candidates being formalized results whose statement a named reviewer has checked against the paper. `Calibrated` requires the two sets to be disjoint, and the must-pass set to be accepted.

**The reports.** `Gate.lean` prints two, and CI's `scripts/pilot-reports.sh` fails unless each is what it prints from the data its proofs check. [The status page](README.md#generated-files) says how to regenerate them.
- **`pilot/reports/first-sample.md`** records the pilot as it first stood: the three withdrawn manuscripts, families 005, 008, 009 and 012, and the synthetic must-pass and must-fail records. It keeps the results of #83's Comparator run, in `pilot/data/comparator-measurements.json`. That run ran the release's lakefile outside Comparator's sandbox, on the same machine, before Comparator did, so its results are measurements, and no challenge counts as run. Its proofs, in `JSG.Pilot.Calibration`, are all by `decide +kernel`:
  - the sample's closure is settled, and no real manuscript in it is accepted;
  - the withdrawn three are not accepted on known axes alone;
  - the synthetic sets are `Calibrated`.
- **`pilot/reports/catalogue.md`** grades all 724 manuscripts, from `pilot/data/catalogue.json`, with Comparator's trusted results (§4). Its proofs, in `JSG.Pilot.CatalogueCalibration`, are by `decide +kernel` and Core's lemmas:
  - every record rejects on its own, so no manuscript is accepted (`no_rescue`);
  - the withdrawn three are not accepted on known axes alone, so the release is `Calibrated`;
  - the closure is settled, since a second round changes nothing (`settled_of_stable`).

## 4. Where things run

**GitHub Actions: Comparator, and anything that builds the release's Lean code.**
- `comparator-full.yml` has shown that the full sandbox works there: Linux 7.0, a systemd user manager and Landlock, on a fresh VM for every run.
- The release's toolchain is `leanprover/lean4:v4.34.1`, the same as ours, so the same tools apply.
- A hosted runner has 4 cores, 16 GB of memory and a 6-hour job limit. It had 86 GB of free disk, and 104 GB once the pilot's workflow removed preinstalled toolchains.
- LibSpec is public, so its minutes cost nothing, and GitHub's free plan runs up to 20 jobs at once.
- **The release's library** is 163,096 Lean modules, with several large dependencies (PrimeNumberTheoremAnd, Carleson and others), and Mathlib's cache covers only Mathlib, so each challenge builds its part of the release from source. `pilot/imports.py` reads each module's header as text, and finds what each challenge builds: the release's own modules that its challenge file and its solution import, transitively, 113,748 in all. `pilot/data/shards.json` counts them for each challenge and each family, and gives each family's build time as two ranges, by source size and by module count.

**The shard plan** (`pilot/plan_shards.py`, `pilot/data/shard-plan.json`, #91). Each shard is one trusted job. Each estimate is the larger end of the import graph's two ranges.
- **Large families.** Any family whose estimate is over 5.0 hours and that has several challenges is split, a challenge per unit: 266, 090 and 013. A unit over 3.5 hours gets a job of its own, and smaller ones share jobs.
- **The control shard,** `control`, is `BogomolovPopInjectivity` alone, about a minute of building. The workflow runs it on its own pull requests, and the negative controls run it too.
- **Every challenge is in exactly one shard,** apart from the control. The script checks this.

**The trusted shards** (`.github/workflows/pilot-shards.yml`, #92). Two jobs:
- **`fetch`, untrusted.** It fetches the release's `lean/` at the pin and runs `lake update`, so the release's lakefile clones the 42 packages at their manifest commits and applies its 23 patches. It packs the tree that leaves, sources only, as one artifact. It runs off main, with `cache-mode: read`, `contents: read` and no credentials in its checkout.
- **`shard`, trusted,** one per shard, each on a fresh runner:
  1. **It fetches the release itself,** at the pin, and checks that it names LibSpec's toolchain, so elan installs nothing the release chose.
  2. **It fetches Mathlib's cache** with LibSpec's own lakefile. LibSpec pins the release's Mathlib commit.
  3. **It rebuilds the release's dependencies with git alone** (`scripts/pilot_deps.py`). The nine packages LibSpec shares come from LibSpec's checkout, and the other 33 are cloned at their commits. Each of the 23 patches is applied to its package, as the lakefile does: `patches/<name>-lean4341.patch` to `.lake/packages/<name>`.
  4. **It compares the untrusted artifact with that rebuild,** byte for byte, and refuses on any difference, a path the tar gives twice among them (`scripts/pilot_tree.py verify`). It reads the artifact as a stream and extracts nothing.
  5. **It freezes the build outputs that came through LibSpec's tooling.** These are the nine packages' `.lake/build` directories, Mathlib's among them, and they're set immutable as root. Comparator lets a build write all of `.lake`, and its README accepts a downloaded Mathlib only if it isn't modified. Before the freeze, `lake build Mathlib` in LibSpec's own `lean/` writes the hash files the cache lacks, which Lake would otherwise write while replaying a module. The freeze is cleared at the end of the job.
  6. **It proves the wrapper's limits and the sandbox are in force,** before the first challenge, and stops otherwise. Comparator always passes `--best-effort` to landrun, and go-landlock's best-effort mode "will succeed without error even when Landlock is not available at all".
     - **The sandbox** (`scripts/sandbox-check.sh`): landrun, run inside the wrapper with the flags Comparator gives a build, must let a write inside `.lake` through. It must refuse a write outside it, in `lean/` or `$HOME`, and a write into the frozen outputs.
     - **The memory limit:** a unit with a 256 MB limit must be able to allocate 64 MB, and must be killed when it tries 512 MB. Each challenge's unit gets 13 GB, below the runner's 16 GB, so that only the challenge is killed.
     - **The same sandbox check** now runs in `scripts/comparator-full.sh` too, whose full sandbox rests on it.
     - **The exports resolve the trusted copies.** Lean resolves a module through the first search-path entry that holds its top-level directory, and lean4export appends the toolchain's library after `LEAN_PATH`. A build can write all of `.lake`, so it could plant a substitute `Mathlib/` or `Init/` in any writable entry ahead of the trusted ones. It could also rename the directories above a frozen one and put a substitute in its place. So:
       - **each frozen output is bind-mounted read-only** at a path outside `.lake` (`scripts/pilot-trusted-lib.sh`), which a rename inside `.lake` can't move;
       - **the exports' `LEAN_PATH` starts with the trusted copies:** the toolchain's `lib/lean`, then those mounts. Only then come the release's outputs and the other packages';
       - **Lean's own resolution checks it,** using `initSearchPath (← findSysroot)` and `findOLean`, as lean4export resolves (`scripts/pilot_resolve.lean`). Every root of the trusted packages must resolve into its mount, and Lean's core into the toolchain. It runs before the first challenge, and after each one before its result is printed.
  7. **It runs Comparator on each challenge** (`scripts/pilot-shard.sh`), with nanoda, inside Comparator's landrun sandbox inside the systemd-run wrapper. `LEAN_PATH` comes from the directories, so `lake env` never runs the release's lakefile outside the sandbox. The config comes from the release's, keeping only the modules, theorems, definitions and permitted axioms, so a command such as an external kernel can't come in through it. A config that names no theorem stops the job, since Comparator would accept it having checked nothing, and so does a `definition_names` that isn't a list of names; `pilot/collect.py` refuses both. Comparator checks a named definition's type, not its body, which the solution gives, so the log names each one.
- **What the trusted job takes from the untrusted one:** only the artifact, which it checks and never builds from. There are no job outputs, and no expression holds anything of the untrusted job.
- **The evidence is the trusted job's log,** which only that job writes:
  - **Results are its unmarked `result:` lines,** in the step "Comparator on the shard" of a job named "Shard … (trusted)" (`pilot/shard_results.py`). The untrusted job could upload an artifact under a trusted job's name, so artifacts aren't read.
    - **Only a dispatched run of this workflow is read.** A pull request's run of it runs that pull request's own scripts.
    - **It reads each job's raw log** from GitHub's API, and finds the step by its own header, up to the next step's header or the job's cleanup. A header that appears twice stops it. gh's own step names can't be relied on: it once named every step of a job "UNKNOWN STEP".
    - **Lines are split at newlines alone,** and only lines with the runner's timestamp count, since `str.splitlines()` also splits at characters such as U+2028 that the release could print inside a marked line.
    - **A job that hasn't finished, or that GitHub has no log for, gives no results** and is listed in the output, so its shard can be rerun. A runner that loses contact with GitHub can leave no log. A download that fails on the way is tried twice more.
    - **Every attempt stays listed,** with its run, its attempt, its job and the LibSpec commit its run used, which says which build of the tools gave it. It also keeps the swap its log gives, so that a result under swap can't be read as one without. A later result replaces an earlier unknown one (cutOff, notStarted, outOfMemory, buildError, kernelsDisagree or tooLarge), and never an acceptance or a rejection. A challenge with both an acceptance and a rejection is listed under `conflicts`, and the collector exits non-zero: each is a case for Marley, and `pilot/collect.py` and `pilot/to_lean.py` refuse a file that lists any.
  - **Nothing of the release's is printed unmarked.** Every line of Comparator's output is prefixed with `comparator|`, with carriage returns turned to spaces. Names from the release's config and tar are printed with repr. So no line the release controls can pass for a result line or a GitHub workflow command.
  - **The logs are kept beyond GitHub's 90 days.** That's GitHub's most for a public repository. `pilot/shard_results.py --logs` saves each trusted job's raw log, byte for byte, with its SHA-256 recorded in `pilot/data/comparator-results.json`, so the logs can be attached to a release, as v1.1's and v1.2's are, and checked against it.
- **The run's settings,** the workflow's inputs besides `shards`, are recorded in each job's log. `lean_threads` is under our patch to Comparator, below.
  - **`cap_seconds`** is the full cap on one challenge: 18000 s, 5 hours, by default, and at most 20400, the job's budget. A challenge never gets more than what's left of that budget when it starts.
  - **`swap_gb`** gives each shard runner that many GB of swap (`scripts/pilot-swap.sh`), which each challenge's unit may use on top of its 13 GB memory limit. At 0, the default, units get none. The probes never do, so swap can't pass one, and with swap allowed, further probes show that it reaches a unit and that the limit still stops one. Each challenge's `result:` line records its cap and its swap, and a `swap:` line before it records the most of its memory that was in swap at once.
- **Each challenge's result** is one of these. Comparator's exit status is recorded by the shell around it, outside the sandbox:
  - **accepted:** Comparator exited 0, after its success line.
  - **rejected:** Comparator exited 1 on one of its own rejections: a mismatched statement or constant, a disallowed axiom, or a refusal by Lean's kernel. nanoda reports a refusal by panicking, and an internal error the same way, so a failure of nanoda alone doesn't count as one. The release's builds print into Comparator's log, so a failed build or export is a build error whatever lines come before it. Comparator's own rejection must be the log's last exception, at the start of a line. It and Lean's kernel lines count only after Comparator's last `Exporting` line, so never in a log without one. A process a build leaves running could still print later; that's within what this still trusts, below.
  - **kernelsDisagree:** nanoda failed while Lean's kernel accepted, and it wasn't killed by SIGKILL. It stays unknown, is flagged as a warning on the run, and every case goes to Marley.
  - **outOfMemory:** the memory limit stopped it: systemd's result for its unit is `oom-kill`, or the kernel counted an OOM kill in the unit's cgroup. It stays unknown. Only an acceptance outranks it, since both kernels had already finished. A rejection in a unit with an OOM kill doesn't count as one.
  - **buildError:** anything else that stopped it. That covers a failed build or export, a crash, and a kill by a signal, nanoda's included: exit 137 is 128 plus SIGKILL, as Lean's `wait` reports a signal. Its detail says which.
  - **tooLarge:** it timed out as the first challenge in its job, whatever its cap, or later with the full cap. It's too large to check yet.
  - **cutOff:** it timed out after other challenges, with less than the full cap, because its shared job was running out of time.
  - **notStarted:** its job ran out before it began.

  A cut-off or unstarted challenge gets one rerun in a job of its own, `solo-<challenge>`. Only a rejection is evidence that fails. Running out of memory, build errors and timeouts stay unknown.
- **How each unit ended** is printed after each challenge, as an unmarked line of ours: `unit: <challenge>: result=… code=… status=… peak_mb=… oom_kills=…`.
  - **Where it comes from:** `scripts/pilot-unit-end.sh`, which systemd runs as the unit's `ExecStopPost`, outside Comparator's sandbox, once the main process has gone. The result, code and status are systemd's. The peak and the kill count are the kernel's, from the unit's cgroup.
  - **What the peak means:** it counts page cache, which the kernel reclaims before it kills anything. So a peak near the limit doesn't mean a unit ran out of memory; the result and the kill count do.
  - **Shown to work in every job:** a probe before the first challenge runs a unit past a 256 MB limit, and the job stops unless that's recorded as out of memory.
- **What ran inside each unit** comes next, as another unmarked line of ours: `sample: <challenge>: threads=… lean_max=… lean_anon_mb=… lean_rss_mb=… nanoda_anon_mb=… unit_anon_mb=… samples=…`.
  - **Where it comes from:** a loop outside the sandbox looks at the unit's cgroup every 5 seconds, and keeps the most each counter reached. It records the setting of `LEAN_NUM_THREADS`, the most Lean processes at once, the largest Lean process's anonymous and total memory, nanoda's anonymous memory, and the whole unit's anonymous memory. It writes its record after each look, so a kill leaves what it saw last.
  - **Why anonymous memory:** Lean maps its `.olean` files, and the kernel can reclaim those pages, so they don't push a unit to the limit. Anonymous memory can't be reclaimed with no swap, so that's what fills the limit.
  - **What it can miss:** a kill can land between looks, so the numbers can stop short of the true peak. A process in the unit could rename itself to distort the counts, but they can't carry text, so nothing of the release's reaches the line.
- **`selftest`, a third job,** runs `scripts/test-pilot-shard.sh` before any shard. It drives `scripts/pilot-shard.sh` through the real wrapper, landrun, caps and memory limit, with a fake comparator acting out each outcome. Its header lists what it checks.

**Shown to bite** (#92 to #96). #92's own run is the positive control: the two trees matched, all 194,331 entries, and Comparator accepted the control shard. Then three throwaway pull requests each tampered with the untrusted job's output, and the trusted job refused each before any build: a challenge file (#93), a dependency changed outside its patch (#94), and the restored toolchain, its `lake` altering a solution file after `lake update` (#95). A fourth had the untrusted job save to the cache, under the trusted job's tools key and under a fresh key, and the cache service refused both (#96). The runs are in this page's text before trim PR 5.

**What this still trusts.** Comparator's README assumes that the lakefile and the import closure of each challenge are "controlled by you or trustworthy" (its assumption 1). It also assumes nothing adversarial was built before the challenge (its assumption 2). Here none of that is LibSpec's. Each of the following runs during Comparator's builds, inside the sandbox, where it can read everything and write all of `.lake` except the frozen outputs. That's also where the challenge's compiled statement lands before Comparator exports it:
- **The release's lakefile.** The trusted job uses it byte for byte as at the pin, and at the pin all 362 lines of it have been read. Besides declaring 30 packages, each pinned to a commit, and its libraries, it has:
  - a library facet that lists ComparatorChallenges' modules;
  - code that checks each patched package's commit and origin, and clones and patches any that are missing;
  - a hook that applies the release's patches after `lake update`.

  Nothing else in it does IO. A new pin would need it read again.
- **The dependencies' lakefiles,** which Lake elaborates for each of the 42 packages. They haven't been read.
- **Every module in each challenge's import closure:** the challenge file, its helpers, and every module of a dependency it imports. Mathlib's and its dependencies' outputs come frozen from LibSpec's tooling, and the exports reach them, and Lean's core, only through read-only paths. Lake's own view inside `.lake` during the builds can still be subverted, but the exports read Mathlib and core from the trusted copies.
- **The solutions built earlier in the same job** (assumption 2). A shared job's earlier solutions could write into the build outputs a later challenge imports, outside the frozen ones. A challenge alone in its job, such as a solo rerun, has no such earlier solutions.

Reading the release's lakefile, freezing what came through LibSpec's tooling, and proving the sandbox is on all narrow this. None of them closes it.

**Our patch to nanoda: its stack.** `scripts/build-comparator-tools.sh` builds nanoda at `d0a02cc` with one line changed: the stack of its checking threads, from 16 MiB to 1 GiB.

```diff
-pub(crate) const STACK_SIZE: usize = 16_777_216;
+pub(crate) const STACK_SIZE: usize = 1_073_741_824;
```

- **Why:** nine challenges aborted nanoda with a stack overflow while Lean's kernel accepted. With the patch, both kernels accepted eight of them, and `SquareDifference` reached the memory limit while nanoda ran.
- **What it changes:** the constant's only use is the stack size of those threads. So it changes no check, only how deep nanoda can recurse before it aborts. Stack pages are committed as they're touched, and they count against each challenge's memory limit.
- **Why 1 GiB:** nanoda's issues [#61](https://github.com/ammkrn/nanoda_lib/issues/61) and [#77](https://github.com/ammkrn/nanoda_lib/issues/77) report checks passing at 1 GiB that overflow at 16 MiB. We didn't measure other sizes first.
- **What it can't fix:** [#62](https://github.com/ammkrn/nanoda_lib/issues/62) reports `SquareDifference` still running at 96 GB with an 8 GiB stack, and [#71](https://github.com/ammkrn/nanoda_lib/pull/71) proposes a change to nanoda's logic for it. We've changed only the stack, so a run like that ends at the memory limit, unknown, as ours did.
- **Which build gave which result:** each attempt in `pilot/data/comparator-results.json` names its run's LibSpec commit, and so the build.
- **Upstream:** nanoda's master has a `stack_size_bytes` option ([#78](https://github.com/ammkrn/nanoda_lib/pull/78)), with a 32 MiB default, and Lean's master bundles that nanoda ([lean4#16185](https://github.com/leanprover/lean4/pull/16185)). Neither Comparator v4.34.0 nor `lake comparator` sets the option, as read on 2026-11-08, and [leanprover/comparator](https://github.com/leanprover/comparator) is archived. Marley's [comment on lean4#16290](https://github.com/leanprover/lean4/issues/16290#issuecomment-6724824285) reports our nine overflows and the 1 GiB rerun.

**Our patch to Comparator, on Marley's call on #103.** `scripts/build-comparator-tools.sh` builds Comparator v4.34.0 with one line changed, in its `safeLakeBuild`:

```diff
-    envPass := #["PATH", "HOME", "LEAN_ABORT_ON_PANIC"]
+    envPass := #["PATH", "HOME", "LEAN_ABORT_ON_PANIC", "LEAN_NUM_THREADS"]
```

- **Why:** the memory limit stopped 11 challenges inside `lake build`, and landrun passes a sandboxed command only the variables Comparator names.
- **What it changes:** a run can now set how many Lean processes a build runs at once, and the size of each one's thread pool. It changes no check: the kernels check the export, however the build was scheduled. `scripts/sandbox-check.sh` mirrors the list, and fails if a set value doesn't reach a sandboxed command.
- **A run that doesn't set it** is unchanged, as landrun omits a variable that isn't set (`processEnvironmentVars` at the commit we build).
- **Who sets it:** the workflow's `lean_threads` input, which reaches the wrapper as `PILOT_LEAN_THREADS`, must be a positive number, and is recorded in each job's log. Only `safeLakeBuild` passes it to its sandbox. Comparator's own process sees it too, and that's where Lean's kernel runs. nanoda doesn't: Comparator writes its config with 4 threads and passes it no variables.
- **Upstream:** [comparator#104](https://github.com/leanprover/comparator/pull/104) makes this change for `safeLakeBuild` and `safeExport`, but leanprover/comparator is archived, so it can't be changed or discussed there. Comparator is deprecated in favour of `lake comparator`, in Lean v4.35.0, whose lists don't name the variable either. Marley reported that in [lean4#16347](https://github.com/leanprover/lean4/issues/16347).

**The results.** Every challenge's trusted result is in `pilot/data/comparator-results.json`, with every attempt. [The report](../pilot/reports/catalogue.md) counts what they leave unknown, under "What's missing, by axis".

**Lewis & Clark's BLT cluster** is for heavy trusted work: LibSpec's own builds, Mathlib-scale experiments and the data work. CLAUDE.md's BLT rule says what agents may do there and what a job file needs to know, and `scripts/blt-build.sbatch` is a sample job.
- **Its public documentation is out of date.** [About the cluster](https://watzek.github.io/BLTdocs/about-the-cluster.html) still says "The cluster runs the CentOS Linux operating system, version 7.4", with Sun Grid Engine.
- **Comparator's sandbox:** Ubuntu 20.04's original 5.4 kernel predates Landlock, which landrun needs: Landlock arrived in Linux 5.13. Whether BLT's kernel has it is unknown. Three commands on BLT settle it: `uname -r`; `cat /sys/kernel/security/lsm`, which lists `landlock` if it's on; and `dmesg | grep landlock`.
- **Ubuntu 20.04 left standard support in May 2025.** That's a reason to keep BLT to trusted work.
- **It never builds the release's Lean code,** even with Landlock:
  - **It would run untrusted code.** Building a Lean library runs that library's code: its macros, elaborators and `initialize` blocks. That would be untrusted code on a shared machine.
  - **It wouldn't help Comparator.** Comparator's README allows a prebuilt `.lake` only if it was "obtained through other means and without compromising your checking environment". A `.lake` built on BLT would need a trusted way back to the checker.
