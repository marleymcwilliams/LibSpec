import JSG.Defs

/-!
Milestone 5 proofs: the core's gap statements that `statements-v5` added. They say what an
accept means for the true values behind a grade, how the verdict behaves as evidence narrows,
and when a rejection is definite. Each theorem restates its frozen statement in
`JSG.Statements` under the same name, and CI's Comparator run checks that it proves exactly
that statement. They need no helper lemma. The last two parts prove `narrows_unknown` and
`windowGrade_spec`, the one theorem each that `statements-v6` and `statements-v7` added.
-/

namespace JSG

variable {ι : Type} (kind : ι → Kind)

theorem accept_bounds_truth (θ : ι → ENNReal) (g h : Grade ι) (x y z : ι → ENNReal)
    (hx : Encloses g x) (hy : Encloses h y)
    (hz : ∀ i, ComposesNoWorse (kind i) (x i) (y i) (z i))
    (hacc : verdict θ (combine kind g h) = .accept) : ∀ i, z i ≤ θ i := by
  unfold verdict at hacc
  split_ifs at hacc with hall
  intro i
  have hi : (combineAxis (kind i) (g i) (h i)).hi ≤ θ i := hall i
  have hzi := hz i
  have hxi := (hx i).2
  have hyi := (hy i).2
  revert hi hzi
  cases kind i with
  | floor =>
    intro hi hzi
    exact le_trans hzi (le_trans (max_le_max hxi hyi) hi)
  | budget =>
    intro hi hzi
    exact le_trans hzi (le_trans (add_le_add hxi hyi) hi)

theorem combine_respects_narrowing {g g' h h' : Grade ι} (hg : Narrows g' g)
    (hh : Narrows h' h) : Narrows (combine kind g' h') (combine kind g h) := by
  intro i
  obtain ⟨hglo, hghi⟩ := hg i
  obtain ⟨hhlo, hhhi⟩ := hh i
  show (combineAxis (kind i) (g i) (h i)).lo ≤ (combineAxis (kind i) (g' i) (h' i)).lo ∧
    (combineAxis (kind i) (g' i) (h' i)).hi ≤ (combineAxis (kind i) (g i) (h i)).hi
  cases kind i with
  | floor => exact ⟨max_le_max hglo hhlo, max_le_max hghi hhhi⟩
  | budget => exact ⟨add_le_add hglo hhlo, add_le_add hghi hhhi⟩

theorem narrowing_keeps_accept (θ : ι → ENNReal) {g g' : Grade ι}
    (hacc : verdict θ g = .accept) (hn : Narrows g' g) : verdict θ g' = .accept := by
  unfold verdict at hacc ⊢
  split_ifs at hacc with hall
  split_ifs with h'
  · rfl
  · exact absurd (fun i => le_trans (hn i).2 (hall i)) h'

theorem definitelyFails_spec (θ : ι → ENNReal) (g : Grade ι) :
    DefinitelyFails θ g ↔ ∀ g' : Grade ι, Narrows g' g → verdict θ g' = .reject := by
  constructor
  · rintro ⟨i, hi⟩ g' hn
    unfold verdict
    split_ifs with hall
    · exact absurd (hall i) (not_le.mpr (lt_of_lt_of_le hi (le_trans (hn i).1 (g' i).le)))
    · rfl
  · intro h
    by_contra hnf
    have hlo : ∀ i, (g i).lo ≤ θ i := fun i => not_lt.mp fun hlt => hnf ⟨i, hlt⟩
    have hrej := h (fun i => Bound.known (g i).lo) fun i => ⟨le_rfl, (g i).le⟩
    unfold verdict at hrej
    split_ifs at hrej with hall
    exact hall hlo

/-! ## statements-v6 -/

theorem narrows_unknown (g : Grade ι) : Narrows g (fun _ => Bound.unknown) :=
  fun _ => ⟨zero_le, le_top⟩

/-! ## statements-v7 -/

variable {St O W : Type}

theorem windowGrade_spec (θ : ι → ENNReal) (run : List (StageRun ι St O W)) :
    verdict θ (windowGrade kind run) = .accept ↔
      ∀ z : ι → ENNReal, Fits kind run z → ∀ i, z i ≤ θ i := by
  have hsnoc : ∀ (pre : List (StageRun ι St O W)) (r : StageRun ι St O W) (i : ι),
      windowGrade kind (pre ++ [r]) i
        = combineAxis (kind i) (windowGrade kind pre i) (r.grade i) := by
    intro pre r i
    simp only [windowGrade, List.foldl_append, List.foldl_cons, List.foldl_nil, seqComp, combine]
  constructor
  · -- Whatever fits is at most the window's upper end, which an accept keeps within θ.
    intro hacc z hz i
    have hle : z i ≤ (windowGrade kind run i).hi := by
      clear hacc
      induction hz with
      | start => exact le_rfl
      | @stage pre r x y z _ hr hz ih =>
        have hzi := hz i
        have hyi := (hr i).2
        rw [hsnoc]
        revert hzi
        cases kind i with
        | floor => exact fun hzi => le_trans hzi (max_le_max ih hyi)
        | budget => exact fun hzi => le_trans hzi (add_le_add ih hyi)
    unfold verdict at hacc
    split_ifs at hacc with hall
    exact le_trans hle (hall i)
  · -- The window's upper ends fit it themselves, so they are within θ.
    intro h
    have hfit : ∀ post pre : List (StageRun ι St O W),
        Fits kind pre (fun i => (windowGrade kind pre i).hi) →
          Fits kind (pre ++ post) (fun i => (windowGrade kind (pre ++ post) i).hi) := by
      intro post
      induction post with
      | nil => intro pre hpre; rwa [List.append_nil]
      | cons r post ih =>
        intro pre hpre
        rw [show pre ++ r :: post = pre ++ [r] ++ post by simp]
        refine ih _ (.stage hpre (y := fun i => (r.grade i).hi)
          (fun i => ⟨(r.grade i).le, le_rfl⟩) fun i => ?_)
        rw [hsnoc]
        cases kind i <;> exact le_rfl
    unfold verdict
    split_ifs with hall
    · rfl
    · exact absurd (h _ (hfit run [] .start)) hall

end JSG
