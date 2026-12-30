import JSG.Defs

/-!
The frozen statements (core v2, from the master guide's Lean stubs). Every definition
they use lives in `JSG.Defs`. Each theorem names a mutant: a plausible wrong
implementation that fails it, proved in `JSG.Tests.Mutants`.
-/

namespace JSG

/-! ## 1. Graded values -/

variable {ι : Type} (kind : ι → Kind)

/-- Combining two grades gives the same grade in either order, whatever kind each
    axis has. -/
theorem combine_comm (g h : Grade ι) : combine kind g h = combine kind h g := by sorry
-- Mutant: overwrite, where the later stage's grade replaces the earlier one.

/-- How three grades are grouped doesn't change their combination, whatever kind
    each axis has. -/
theorem combine_assoc (g h k : Grade ι) :
    combine kind (combine kind g h) k = combine kind g (combine kind h k) := by sorry
-- Mutant: averaging budgets, (a + b) / 2, is commutative but not associative.

/-- Sequential and parallel composition agree: interchange is an equation. -/
theorem interchange : Interchange (seqComp kind) (parComp kind) := by sorry
-- Mutant: JSG V's rule (max on every axis in sequence, + on budgets in parallel).

/-! ## 2. Verdicts and residuals -/

/-- Soundness: an axis whose upper bound exceeds its threshold rejects the whole
    grade. An unknown, [0, ∞], rejects whenever its threshold is finite, and so does
    anything it combines into, such as [5, ∞]. -/
theorem verdict_sound (θ : ι → ENNReal) (g : Grade ι) (i : ι)
    (hover : θ i < (g i).hi) : verdict θ g = .reject := by sorry
-- Mutant: a verdict that reads `lo` instead of `hi` accepts unknowns. A bare threshold
-- check under SCp1's order does the same, since that order puts ⊥ below every value
-- (a known defect in the master guide). A gate that rejects only unknowns fails it
-- too: it accepts [2, 2] under θ = 1.

/-- Completeness: complete evidence within θ is accepted. -/
theorem verdict_complete (θ : ι → ENNReal) (g : Grade ι)
    (hk : ∀ i, (g i).lo = (g i).hi) (hin : ∀ i, (g i).lo ≤ θ i) :
    verdict θ g = .accept := by sorry
-- Mutant: the always-REJECT gate, which satisfies every safety theorem here.

/-- When θ is finite and stage one fits within it, checking stage two against the
    residual it leaves is the same as checking the total. -/
theorem residual_spec (θ x y : ENNReal) (hθ : θ ≠ ⊤) (hx : x ≤ θ) :
    y ≤ residual θ x ↔ x + y ≤ θ := by sorry
-- Mutant: checking each stage against the full θ accepts x = y = θ.

/-- No confidence inflation: with a noninterfering grader, metrics cannot flip the verdict. -/
theorem no_flip {E : Type} (θ : ι → ENNReal) (gradeOf : Evidence E → Grade ι)
    (hni : Noninterfering gradeOf) (r : E) (m m' : List (String × Float)) :
    verdict θ (gradeOf ⟨r, m⟩) = verdict θ (gradeOf ⟨r, m'⟩) := by
  rw [hni r m m']
-- Mutant: the same grader; Mutants.lean exhibits metrics that flip its verdict.

/-! ## 3. Loader: safety and progress, kept separate -/

/-- Every state reachable from one that satisfies the invariant satisfies it too.
    This holds for any Loader; it says nothing about a concrete one until one is built. -/
theorem Loader.safe {S O : Type} [Preorder O] (L : Loader S O) {s t : S}
    (hs : L.Inv s) (hr : Relation.ReflTransGen L.step s t) : L.Inv t := by sorry
-- Mutant: a step that skips one L-check still terminates but breaks this.

/-- Progress: no infinite run. -/
theorem Loader.terminates {S O : Type} [Preorder O] [WellFoundedLT O]
    (L : Loader S O) : WellFounded (fun t s => L.step s t) := by sorry
-- Mutant: a retry that re-emits the same obligation cannot satisfy `progress`.

/-! ## 4. Frontier charge -/

variable {E : Type} [NormedAddCommGroup E]

/-- Additive under concatenation, so regrouping can't change it. -/
theorem charge_append (A : ENNReal) (j₁ j₂ : List E) :
    charge A (j₁ ++ j₂) = charge A j₁ + charge A j₂ := by sorry
-- Mutant: v1's merged-jump charge A · ‖Σ jumps‖, under which [v] ++ [-v] costs 0
-- but [v] and [-v] cost 2A‖v‖.

/-- Chattering costs twice a single jump: `[v, -v]` is charged 2·A·‖v‖, which is 0
    only when A = 0 or v = 0. -/
theorem charge_chatter (A : ENNReal) (v : E) :
    charge A [v, -v] = 2 * A * (‖v‖₊ : ENNReal) := by sorry
-- Mutant: v1's merged-jump charge, under which (v, -v) costs 0.

/-! ## 5. Policy lattice -/

variable {P : Type} [CompleteLattice P]   -- larger = stricter

/-- Expiry can only make the policy stricter. -/
theorem expiry_tightens (B : P) {a a' : Set P} (h : a' ⊆ a) :
    effective B a ≤ effective B a' := by sorry
-- Mutant: "revert to the most recent policy", which can land on a weaker one.

/-- The bridge: a stricter dial never admits more inputs. Dials are larger when
    stricter, and `threshold` turns a dial into the threshold the verdict reads. -/
theorem bridge {Inp : Type} (gradeOf : Inp → Grade ι) {dial₁ dial₂ : ι → ENNReal}
    (h : dial₁ ≤ dial₂) :
    {x | verdict (threshold dial₂) (gradeOf x) = .accept}
      ⊆ {x | verdict (threshold dial₁) (gradeOf x) = .accept} := by sorry
-- Mutant: a threshold dial stored un-inverted (`id` in place of `threshold`), so
-- "stricter" raises θ.

/-- For any weight and readings, and any nonnegative cap, JSG IV's capped fold never
    exceeds the cap, so its nightly check can never fail. This documents a defect, not
    a guarantee. -/
theorem fold_check_vacuous (Rmax lam : ℝ) (h : 0 ≤ Rmax) (rs : List ℝ) :
    fold Rmax lam rs ≤ Rmax := by sorry
-- Mutant: the uncapped fold, a plain weighted sum, whose nightly check can fail;
-- the cap is what makes the check vacuous.

/-! ## 6. Calibration -/

/-- Every failure class that leaves the must-fail set leaves in a signed step: in a
    history the gate accepts, if a class is in MF at step s and gone at step t, some
    step u between them removed it, and that removal was signed. -/
theorem mfGate_signed {C : Type} (signed : Set C → Prop) (MF : ℕ → Set C)
    (hg : ∀ t, mfGate signed (MF t) (MF (t + 1))) {s t : ℕ} (hst : s ≤ t) {c : C}
    (hs : c ∈ MF s) (ht : c ∉ MF t) :
    ∃ u, s ≤ u ∧ u < t ∧ c ∈ MF u \ MF (u + 1) ∧ signed (MF u \ MF (u + 1)) := by sorry
-- Mutant: a gate that accepts every change, run on Draft0–7's history, which dropped
-- GOLDEN_RULE_BREACH with nothing signed. That class sits outside the v1 gate
-- (decisions/RAILS.md); the history still breaks the gate's rule.

/-! ## 7. No-Zeno kernel (analysis layer, corrected form) -/

/-- If the signed distance moves no faster than `Smax`,
    going from `+r` to `-r` takes at least `2r / Smax`. -/
theorem dwell_lower_bound {d : ℝ → ℝ} {Smax r t₁ t₂ : ℝ} (hS : 0 < Smax)
    (hlip : ∀ s t, |d t - d s| ≤ Smax * |t - s|)
    (h₁ : d t₁ = r) (h₂ : d t₂ = -r) (ht : t₁ ≤ t₂) :
    2 * r / Smax ≤ t₂ - t₁ := by sorry
-- Mutant: JSG I's version, which assumes |ḋ| ≥ α at the frontier instead of a speed
-- bound; a trajectory with |ḋ| = 100α crosses far faster than the claimed τ_min.

/-! ## statements-v2

Sections 8 to 11 were added for `statements-v2` (guide/CHANGELOG.md); nothing above them
changed. -/

/-! ## 8. Leases (PDE I4b) -/

/-- Soundness for leased evidence: an axis over its threshold, or wider than its lease,
    rejects the whole grade. -/
theorem lease_sound (θ β : ι → ENNReal) (g : Grade ι) (i : ι)
    (hout : θ i < (g i).hi ∨ β i < (g i).width) : leaseVerdict θ β g = .reject := by sorry
-- Mutant: SirusSC's interval lift `QPrime`, whose one guard rejects ⊥
-- (`guard_no_bottom`) and which never reads a width: [0, 5] passes on an axis leased 1
-- under θ = 10. A gate that checks only widths, as PDE I4b's unknowns cap does on its
-- own, fails it too: it accepts [5, 5] under θ = 1.

/-- Completeness for leased evidence: if every axis is within both its threshold and its
    lease, the grade is accepted. -/
theorem lease_complete (θ β : ι → ENNReal) (g : Grade ι) (hlease : WithinLease β g)
    (hin : ∀ i, (g i).hi ≤ θ i) : leaseVerdict θ β g = .accept := by sorry
-- Mutant: SirusSC's `Q`, where an axis holds a value or ⊥ and every guard rejects ⊥
-- (`C_UNK_PRICED`). A reading wider than a point can only be ⊥ there, so [0, 1] leased 1
-- is rejected under θ = 1.

/-! ## 9. Typed obligations (JSG V §3) -/

variable {St O W : Type}

/-- Pass-soundness: split a passing window's run at any stage. Everything pending before
    that stage, or emitted by it, is cleared by that stage or a later one: a ticket by
    its own stage, and an obligation by its authority, with a witness of its type. -/
theorem pass_sound (θ β : ι → ENNReal) (M : DischargeMatrix St O W) (stages : Multiset St)
    (carried : Multiset O) (pre post : List (StageRun ι St O W)) (r : StageRun ι St O W)
    (hpass : Passes kind θ β M stages carried (pre ++ r :: post)) {p : Pending St O}
    (hp : p ∈ pendingAfter M (windowStart stages carried) pre + r.emits.map Pending.obl) :
    ∃ s ∈ r :: post, M.Clears s p := by sorry
-- Mutant: JSG V's displayed transition with its matrix, which lists PR or EF for
-- RetuneDisabledInRed and leaves the issuer check to a parenthetical: PR discharges one
-- that EF issued Stage-scoped, which only EF may discharge.

/-- Completeness: a window passes if its grade is within its thresholds and leases, and
    its last stage clears everything still pending, the obligations it emits included. -/
theorem pass_complete (θ β : ι → ENNReal) (M : DischargeMatrix St O W) (stages : Multiset St)
    (carried : Multiset O) (pre : List (StageRun ι St O W)) (r : StageRun ι St O W)
    (hgrade : leaseVerdict θ β (windowGrade kind (pre ++ [r])) = .accept)
    (hlast : ∀ p ∈ pendingAfter M (windowStart stages carried) pre + r.emits.map Pending.obl,
      M.Clears r p) :
    Passes kind θ β M stages carried (pre ++ [r]) := by sorry
-- Mutant: JSG V's I_Σ-Progress read as part of passing, as its CI check runs it on
-- passing runs, on JSG V's Σ, which holds obligations but no tickets: Σ must fall in the
-- Dershowitz–Manna order at every stage. A window's obligations start empty, which
-- can't fall, so no window passes.

/-! ## 10. A concrete Loader (SCp3 §3 and §6; JSG V §3) -/

variable {Bytes D : Type}

/-- Safety for the concrete Loader: every step preserves its invariant, L1–L10. With
    `LoaderStep.progress`, this makes it a `Loader`, so `Loader.safe` covers its runs. -/
theorem LoaderStep.inv_step (prims : Prims Bytes D) (M : DischargeMatrix St O W)
    (s t : LoaderState ι St O Bytes D) (hs : LoaderInv kind prims s)
    (h : LoaderStep kind prims M s t) : LoaderInv kind prims t := by sorry
-- Mutant: SCp3's T-Row, whose premises check I1–I5 and the budget but not I8, leaving it
-- to T-Accept: a row whose debit pushes round-off past ε_max is accepted, and L8 fails.
-- SirusSC's axis-leak check fails it too: an adapter missing from its declaration table
-- may write any axis, and L6 fails.

/-- Progress for the concrete Loader: every step lowers what is pending in the
    Dershowitz–Manna order. With `LoaderStep.inv_step`, this makes it a `Loader`, so when
    the order on obligations is well-founded, `Loader.terminates` rules out an infinite
    run. -/
theorem LoaderStep.progress [Preorder O] (prims : Prims Bytes D) (M : DischargeMatrix St O W)
    (s t : LoaderState ι St O Bytes D) (h : LoaderStep kind prims M s t) :
    Multiset.IsDershowitzMannaLT t.pending s.pending := by sorry
-- Mutant: JSG V's progress lemma in place of the ticket, which lets a stage run if it
-- discharges an obligation *or* emits only smaller ones: a stage that discharges
-- RequiresHitmap and emits OmegaPrecond, which ranks above it, raises what is pending.
-- SCp3's check rules fail it too, since T-AdapterAttest, T-AxisIsolation, T-AdapterMono
-- and T-Attest each step s ⇒ s.

/-! ## 11. Residual threading -/

/-- When θ is finite, threading it through any number of stages accepts exactly when
    their total is within θ. An overspent stage fails its own check, so the threading
    fails there, whatever the later stages spend. -/
theorem threads_spec (θ : ENNReal) (hθ : θ ≠ ⊤) (xs : List ENNReal) :
    Threads θ xs ↔ xs.sum ≤ θ := by sorry
-- Mutant: v1's residual check alone, which checks each later stage against what the
-- earlier ones left but not that they fit. Once stage one overspends, the residual
-- truncates to 0, which a stage of 0 still fits (θ = 1, stages 2 then 0).

/-! ## statements-v3

Sections 12 to 14 were added for `statements-v3` (guide/CHANGELOG.md); nothing above them
changed. -/

open MeasureTheory InformationTheory

/-! ## 12. CVaR tail to level (PDE §9) -/

variable {Ω : Type} [MeasurableSpace Ω]

/-- Tail to level, with no constant lost (PDE Lemma 9.1, C₀ = 1): if a loss's CVaR at tail
    mass α is at most ε, the loss exceeds ε on a set of measure at most α. -/
theorem cvar_tail_to_level (μ : Measure Ω) (α : ENNReal) {X : Ω → ENNReal}
    (hX : AEMeasurable X μ) {ε : ENNReal} (h : cvar μ α X ≤ ε) :
    μ {ω | ε < X ω} ≤ α := by sorry
-- Mutant: PDE Lemma 9.1's own conclusion, that every cell outside the tail has E < ε_CKN.
-- With every constant at 1 that reads μ{X ≥ ε} ≤ α, which a loss equal to ε everywhere
-- breaks: its CVaR is ε, and all of its mass sits at ε.

/-! ## 13. Local KL–Fisher bound (JSG I, Theorem 2) -/

variable {V : Type} [NormedAddCommGroup V] [InnerProductSpace ℝ V] [CompleteSpace V]

/-- JSG I's local KL–Fisher bound, in whitened coordinates. Along the segment from 0 to θ, let
    the log-partition function have gradient κ, the mixed cumulants, and Hessian H, the Fisher
    information, within L‖x‖ of the identity. If the statistics are centered, θ is an interior
    natural parameter and L‖θ‖ ≤ ε ≤ 1, the KL divergence of P_θ from P₀ is within a factor
    1 ± ε of half the squared norm of κ(θ). -/
theorem kl_fisher_local (μ : Measure Ω) [IsProbabilityMeasure μ] (T : Ω → V)
    (κ : V → V) (H : V → V →L[ℝ] V) {L ε : ℝ} {θ : V}
    (hgrad : ∀ x ∈ segment ℝ 0 θ, HasGradientAt (logPartition μ T) (κ x) x)
    (hhess : ∀ x ∈ segment ℝ 0 θ, HasFDerivAt κ (H x) x)
    (hcenter : κ 0 = 0)
    (hlip : ∀ x ∈ segment ℝ 0 θ, ‖H x - 1‖ ≤ L * ‖x‖)
    (hint : θ ∈ interior {x | Integrable (fun ω => Real.exp (inner ℝ x (T ω))) μ})
    (hr : L * ‖θ‖ ≤ ε) (hε : ε ≤ 1) :
    ENNReal.ofReal ((1 - ε) / 2 * ‖κ θ‖ ^ 2) ≤ klDiv (expFamily μ T θ) μ ∧
      klDiv (expFamily μ T θ) μ ≤ ENNReal.ofReal ((1 + ε) / 2 * ‖κ θ‖ ^ 2) := by sorry
-- Mutant: jsg-lab's FisherContext (stats/fisher.py), which reads the bound in raw
-- coordinates: it takes L_ψ from the features' raw third absolute moments and never
-- whitens, so H 0 needn't be the identity. For a ±1/4 feature, ε = 0.1 and L_ψ = 1/64 give
-- r = 6.4; at θ = 8 log 2, inside it, KL ≈ 0.47 exceeds (1 + ε)/2 · κ²/F ≈ 0.43.

/-! ## 14. DRO envelope identity (JSG II, ρ-sensitivity) -/

/-- The envelope identity dv/dρ = η* (JSG II, ρ-sensitivity), for a dual value v(ρ), the
    infimum over multipliers η in S of ηρ + g(η): if η*(ρ) attains it at every radius near ρ₀
    and is continuous at ρ₀, then v has derivative η*(ρ₀) at ρ₀. -/
theorem dro_envelope (S : Set ℝ) (g : ℝ → ℝ) (ηstar : ℝ → ℝ) {ρ₀ : ℝ}
    (hmin : ∀ᶠ ρ in nhds ρ₀, ηstar ρ ∈ S ∧ ∀ η ∈ S, ηstar ρ * ρ + g (ηstar ρ) ≤ η * ρ + g η)
    (hcont : ContinuousAt ηstar ρ₀) :
    HasDerivAt (dualValue S g) (ηstar ρ₀) ρ₀ := by sorry
-- Mutant: JSG II's KL dual with η read as the tilt, as in its e^{ηℓ}. Its bounds are then
-- ρ/η + (1/η) log E[e^{ηℓ}], whose slope in ρ is 1/η*, not η*. For a Gaussian loss of
-- variance 2 the dual is 2√ρ and η* = √ρ: at ρ = 4 the slope is 1/2, but η* = 2.

/-! ## statements-v4

Section 15 was added for `statements-v4` (guide/CHANGELOG.md); nothing above it changed. -/

/-! ## 15. Executable twins (guide/EXECUTABLE_GATE.md §1) -/

/-- The twin of a known value stands for that value, known. -/
theorem xknown_agrees (x : WithTop ℚ≥0) : (XBound.known x).toBound = Bound.known (xcast x) := by
  sorry
-- Mutant: a reading taken as an upper bound only, [0, x], which forgets that x is known:
-- the known 1 becomes [0, 1], whose width is 1, not 0.

/-- The twin of the unknown stands for the unknown, [0, ∞]. -/
theorem xunknown_agrees : XBound.unknown.toBound = Bound.unknown := by sorry
-- Mutant: an unknown at the bottom of the order, [0, 0], as SCp1's order puts ⊥ below every
-- value and SirusSC's `Q.leq` lets ⊥ pass any bound.

/-- Combining twins and then casting is combining their casts: max on floors, + on
    budgets. -/
theorem xcombine_agrees (g h : XGrade ι) :
    (xcombine kind g h).toGrade = combine kind g.toGrade h.toGrade := by sorry
-- Mutant: SirusSC's `Interval.join` and `Interval.plus`, where ⊥ absorbs. On a floor, the
-- unknown combined with the known 1 stays [0, ∞], where `combine` gives [1, ∞].

/-- On finitely many axes, the twin verdict is the frozen verdict on the cast threshold
    and grade, so `verdict_sound` and `verdict_complete` hold of it. -/
theorem xverdict_agrees [Fintype ι] (θ : ι → WithTop ℚ≥0) (g : XGrade ι) :
    xverdict θ g = verdict (xcast ∘ θ) g.toGrade := by sorry
-- Mutant: SirusSC's `Q.leq` as a threshold check, which skips an axis holding ⊥
-- ("bottom <= x"): it accepts the unknown under θ = 1.

/-- The twin residual casts to the frozen residual, ∞ − ∞ = 0 included. -/
theorem xresidual_agrees (θ x : WithTop ℚ≥0) :
    xcast (xresidual θ x) = residual (xcast θ) (xcast x) := by sorry
-- Mutant: v1's check of each stage against the full θ, a residual that returns θ:
-- θ = x = 1 leaves 1, not 0.

/-- The twin threading test returns `true` exactly when the cast budget threads through
    the cast stages. -/
theorem xthreads_agrees (θ : WithTop ℚ≥0) (xs : List (WithTop ℚ≥0)) :
    xthreads θ xs = true ↔ Threads (xcast θ) (xs.map xcast) := by sorry
-- Mutant: v1's residual check alone, `threads_spec`'s mutant, run on the twins: θ = 1 with
-- stages 2 then 0 passes, though stage one overspends.

/-- The twin width casts to the frozen width. A known ∞, such as [∞, ∞], has width 0. -/
theorem xwidth_agrees (b : XBound) : xcast b.width = b.toBound.width := by sorry
-- Mutant: a width that is ∞ whenever the upper end is, as a floating-point gate finds it:
-- there ∞ − ∞ is NaN, which no finite lease admits. [∞, ∞] gets width ∞, not 0.

/-- On finitely many axes, the twin lease verdict is the frozen one on the cast
    thresholds, leases and grade, so `lease_sound` and `lease_complete` hold of it. -/
theorem xleaseVerdict_agrees [Fintype ι] (θ β : ι → WithTop ℚ≥0) (g : XGrade ι) :
    xleaseVerdict θ β g = leaseVerdict (xcast ∘ θ) (xcast ∘ β) g.toGrade := by sorry
-- Mutant: SirusSC's `QPrime`, which never reads a width, run on the twins: [0, 5] leased 1
-- passes under θ = 10.

/-! ## statements-v5

Section 16 was added for `statements-v5` (guide/CHANGELOG.md); nothing above it changed. -/

/-! ## 16. Narrowing, enclosure and definite failure (guide/ROADMAP.md, Milestone 5) -/

/-- What an accept means: suppose two stages' grades enclose their true values, and the true
    values compose no worse than `combine` assumes. If the verdict accepts the combined grade,
    the true composed value is within θ on every axis. -/
theorem accept_bounds_truth (θ : ι → ENNReal) (g h : Grade ι) (x y z : ι → ENNReal)
    (hx : Encloses g x) (hy : Encloses h y)
    (hz : ∀ i, ComposesNoWorse (kind i) (x i) (y i) (z i))
    (hacc : verdict θ (combine kind g h) = .accept) : ∀ i, z i ≤ θ i := by sorry
-- Mutant: JSG V's rule, max on every axis in sequence (`jsgVSeq`), on a budget axis. Two
-- stages that each cost 1 combine to [1, 1], which passes θ = 1, though together they cost 2.

/-- `combine` respects narrowing: narrowing either grade narrows their combination, so more
    evidence about a stage can only narrow the grade it combines into. -/
theorem combine_respects_narrowing {g g' h h' : Grade ι} (hg : Narrows g' g)
    (hh : Narrows h' h) : Narrows (combine kind g' h') (combine kind g h) := by sorry
-- Mutant: an unknown stage that drops out of the combination, as an axis a grade leaves out
-- does in SirusSC's `Q`. On a floor, the known 1 with the unknown gives [1, 1], but with the
-- known 2 in place of the unknown it gives [2, 2], outside [1, 1].

/-- Narrowing keeps an acceptance: however an accepted grade's intervals narrow, the verdict
    still accepts, so more evidence never turns an acceptance into a rejection. -/
theorem narrowing_keeps_accept (θ : ι → ENNReal) {g g' : Grade ι}
    (hacc : verdict θ g = .accept) (hn : Narrows g' g) : verdict θ g' = .accept := by sorry
-- Mutant: a verdict that reads `lo` (`verdictLo`). It accepts the unknown under θ = 1, but
-- rejects [2, 2], which narrows it.

/-- Definite rejection: a grade fails definitely, with some axis's lower end above its
    threshold, exactly when every grade that narrows it is rejected. Otherwise the point at
    each axis's lower end narrows it and is accepted, so any rejection it gets is one that more
    evidence can undo. -/
theorem definitelyFails_spec (θ : ι → ENNReal) (g : Grade ι) :
    DefinitelyFails θ g ↔ ∀ g' : Grade ι, Narrows g' g → verdict θ g' = .reject := by sorry
-- Mutant: SCp1's single kind of rejection, which a missing input earns as a failing one does:
-- a test that counts every rejected grade as a definite failure. Under θ = 1 it counts the
-- unknown, though the known 1 narrows the unknown and is accepted.

/-! ## statements-v6

Section 17 was added for `statements-v6` (guide/CHANGELOG.md); nothing above it changed. -/

/-! ## 17. What the unknown is (guide/STATEMENTS_REVIEW.md, the gamers' candidate 1) -/

/-- Every grade narrows the grade that is unknown on every axis: the unknown, [0, ∞], knows
    least, so any evidence narrows it. With `verdict_sound`, an axis left unknown rejects
    under any finite threshold. -/
theorem narrows_unknown (g : Grade ι) : Narrows g (fun _ => Bound.unknown) := by sorry
-- Mutant: an unknown at the bottom of the order, [0, 0], as SCp1's order puts ⊥ below every
-- value and SirusSC's `Q.leq` lets ⊥ pass any bound. The known 1 doesn't narrow it.

/-! ## statements-v7

Section 18 was added for `statements-v7` (guide/CHANGELOG.md); nothing above it changed. -/

/-! ## 18. What a window's verdict means -/

/-- What a window's verdict means, however many stages it has: it accepts exactly when every
    true value that fits the window's evidence is within its threshold. Take a design's parts
    and wires as the stages: an accepted design is then within its limits as far as its evidence
    can say, and one is rejected only if its evidence leaves room for a breach. -/
theorem windowGrade_spec (θ : ι → ENNReal) (run : List (StageRun ι St O W)) :
    verdict θ (windowGrade kind run) = .accept ↔
      ∀ z : ι → ENNReal, Fits kind run z → ∀ i, z i ≤ θ i := by sorry
-- Mutant: JSG V's rule, max on every axis in sequence (`jsgVSeq`), on a budget axis. Two stages
-- that each cost 1 pass θ = 1, though together they can cost 2. Two gamers fail the other half,
-- both from SirusSC. Under θ = 1, `pointsVerdict` rejects a stage at [0, 1], and on a floor
-- `floorAdd` rejects two stages at rate 1, though nothing that fits either window is above 1.

end JSG
