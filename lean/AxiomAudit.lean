import JSG.Solution
import JSG.Tests
import JSG.Harness
import JSG.Pilot

/-!
Axiom audit, run by `scripts/check.sh` after the build.

`#audit_sweep` audits every module it finds on disk under `JSG/`, so a new module is audited
without anyone editing this file. It leaves out, each by its exact path:
- `JSG/Statements.lean`, which can't be imported beside the proofs, since each proof restates
  its theorem under the frozen name. `JSG.lean`, which imports it, sits beside `JSG/`, not in
  it, so the sweep doesn't reach it either;
- `JSG/Tests/Comparator/`, whose fixtures can't be imported together: the challenge, the
  solution and the mutant each declare `double_eq`.

It reaches the modules through four roots: `JSG.Solution`, which imports every proof file (and
so `JSG.Defs` and the lemmas they use), `JSG.Tests`, which imports every test file,
`JSG.Harness`, which imports every harness file, and `JSG.Pilot`, which imports every pilot
file.

It audits every declaration a swept module declares, internal names included:
- **Axioms.** Each theorem and definition with a name of its own, private ones included, gets
  a line, as `#print axioms` prints it. The rest, such as a match's equations, a name that
  starts with `_`, an inductive type or a constructor, are audited together in one pass, whose
  line gives their count and the axioms they use. The audit fails on any axiom but `propext`,
  `Classical.choice` and `Quot.sound` (including `sorryAx`).
- **Compiled code.** It fails on a declaration that is unsafe or partial, that has an
  `implemented_by` or `extern` attribute, or that runs when its module is imported (`[init]`).
  Each lets compiled code differ from the definitions the theorems are about, or run while a
  later module builds, and leanchecker skips unsafe and partial constants. Lean gives each
  recursive definition it compiles a partial twin, `<name>._unsafe_rec`, for the compiled code;
  that twin passes when `<name>` is a safe definition in the same module. A `partial def` is an
  opaque constant, so its own twin still fails.

It fails, and this file doesn't compile, if
- a module on disk isn't imported through those roots;
- a module it sweeps declares an axiom, in whatever syntax;
- a declaration is unsafe, partial, implemented_by, extern or init, as above;
- a proof, lemma or test module declares no public theorem;
- it finds no proof module or no test module;
- a theorem named after it wasn't among those it audited.

A module outside `JSG/Proofs/`, `JSG/Lemmas/` and `JSG/Tests/`, such as `JSG/Defs.lean` or a
harness or pilot module, may declare no theorem. Every declaration it declares is audited like
the rest.

The sweep's last line counts the theorems and definitions that got a line of their own.
`scripts/check.sh` fails unless the output has a line for each of them and for each
`#print axioms` below, the line for the rest, and the line for compiled code.

The by-name list from before the sweep stays, and the sweep must cover it; it can go
once you're satisfied that it does.

It imports the proofs (`JSG.Solution`) rather than `JSG`: each proof restates its
theorem under the frozen name, so the proofs and `JSG.Statements` can't be imported
together. No test module imports `JSG.Statements`, so the tests can sit beside the proofs.
-/

open Lean Elab Command

/-- The module a file under `base` holds: `JSG/Tests/Mutants.lean` holds
    `JSG.Tests.Mutants`. -/
def auditModuleName (base file : System.FilePath) : Name :=
  ((file.withExtension "").components.drop base.components.length).foldl Name.mkStr .anonymous

/-- The paths under `JSG/` the sweep leaves out, as components: the frozen statements, and the
    Comparator fixtures' directory. -/
def auditLeftOut : List (List String) :=
  [["JSG", "Statements.lean"], ["JSG", "Tests", "Comparator"]]

/-- The modules on disk under `base/JSG/`, sorted, less `auditLeftOut`, each with whether it
    must declare a public theorem: a proof, lemma or test module must. -/
def auditModulesOnDisk (base : System.FilePath) : IO (Array (Name × Bool)) := do
  let root := base / "JSG"
  unless ← root.isDir do return #[]
  let rel (p : System.FilePath) : List String := p.components.drop base.components.length
  let leftOut (p : System.FilePath) : Bool := auditLeftOut.any fun l => l.isPrefixOf (rel p)
  let files ← root.walkDir (enter := fun d => pure !(leftOut d))
  let mods := (files.filter fun f => f.extension == some "lean" && !leftOut f).map fun f =>
    (auditModuleName base f,
      ["Proofs", "Lemmas", "Tests"].any fun d => ["JSG", d].isPrefixOf (rel f))
  return mods.qsort fun a b => Name.lt a.1 b.1

/-- Whether a declaration's name is its own: every name but the auxiliary ones Lean generates
    with internal names. A private name, `_private.<module>.0.<name>`, is internal too, so it's
    read as `<name>`. -/
def auditedName (n : Name) : Bool :=
  !((privateToUserName? n).getD n).isInternal

/-- A module's declarations, split into those that get a line of their own, its theorems and
    definitions with names of their own, and the rest, which the one pass audits: internal
    names, a name written to start with `_` among them, and every inductive type, constructor
    and recursor. Nothing is left out. -/
def auditSplit (cs : Array ConstantInfo) : Array ConstantInfo × Array ConstantInfo :=
  cs.partition fun
    | .thmInfo t => auditedName t.name
    | .defnInfo d => auditedName d.name
    | .opaqueInfo d => auditedName d.name
    | _ => false

/-- The axioms in `axs` other than `propext`, `Classical.choice` and `Quot.sound`. -/
def beyondThree (axs : Array Name) : Array Name :=
  axs.filter fun a => !#[``propext, ``Classical.choice, ``Quot.sound].contains a

/-- The first axiom among a module's declarations, if any. A swept module may declare none,
    so no syntax that `scripts/lean_scan.py` misses can hide one. -/
def declaredAxiom? (cs : Array ConstantInfo) : Option Name :=
  cs.findSome? fun
    | .axiomInfo a => some a.name
    | _ => none

/-- Whether `n` is the partial twin Lean adds for the compiled code of a recursive definition:
    `<name>._unsafe_rec`, where `<name>` is a safe definition in the same module. A
    `partial def` is an opaque constant, so its own twin isn't one. -/
def generatedTwin (env : Environment) (n : Name) : Bool :=
  match n with
  | .str p "_unsafe_rec" =>
    match env.find? p with
    | some (.defnInfo d) => d.safety == .safe && env.getModuleIdxFor? p == env.getModuleIdxFor? n
    | _ => false
  | _ => false

/-- Why a declaration's compiled code could differ from the definitions its theorems are about,
    or run while a later module builds, if it could. -/
def compiledAway? (env : Environment) (c : ConstantInfo) : Option String :=
  if c.isUnsafe then some "is unsafe"
  else if c.isPartial && !generatedTwin env c.name then some "is partial"
  else if (Compiler.getImplementedBy? env c.name).isSome then some "has @[implemented_by]"
  else if isExtern env c.name then some "has @[extern]"
  else if (getInitFnNameFor? env c.name).isSome || isIOUnitInitFn env c.name then
    some "runs when its module is imported ([init])"
  else none

/-- Audits one module: prints a line for each declaration with a line of its own, as
    `#print axioms` does, and returns its theorems' names, how many definitions it printed, the
    rest of its declarations, and those `compiledAway?` names. Fails if `m` isn't imported, if
    it declares an axiom, or if it declares no public theorem and `requireTheorems` is set. -/
def auditModule (m : Name) (requireTheorems : Bool) :
    CommandElabM (Array Name × Nat × Array Name × Array (Name × String)) := do
  let env ← getEnv
  let some idx := env.getModuleIdx? m
    | throwError "axiom audit: {m} is not imported"
  let some data := env.header.moduleData[idx]?
    | throwError "axiom audit: no module data for {m}"
  if let some a := declaredAxiom? data.constants then
    throwError "axiom audit: {m} declares the axiom {a}"
  -- It must still declare a public theorem: Lean generates private theorems too, such as a
  -- match's equations, so those don't count here.
  let hasPublic := data.constants.any fun
    | .thmInfo t => !t.name.isInternal
    | _ => false
  if !hasPublic && requireTheorems then
    throwError "axiom audit: {m} declares no theorems"
  let (own, rest) := auditSplit data.constants
  for c in own do
    let axioms ← collectAxioms c.name
    if axioms.isEmpty then
      logInfo m!"'{c.name}' does not depend on any axioms"
    else
      logInfo m!"'{c.name}' depends on axioms: {axioms.qsort Name.lt |>.map MessageData.ofConstName |>.toList}"
  let thms := own.filterMap fun
    | .thmInfo t => some t.name
    | _ => none
  let compiled := data.constants.filterMap fun c => (compiledAway? env c).map (c.name, ·)
  return (thms, own.size - thms.size, rest.map (·.name), compiled)

/-- Audits every declaration in every module on disk under `JSG/` (see the module docstring).
    Each name after it must be among the audited theorems. -/
elab "#audit_sweep" required:ident* : command => do
  let base := (System.FilePath.mk (← getFileName)).parent.getD "."
  let mods ← auditModulesOnDisk base
  let under (d : Name) : Bool := mods.any fun (m, _) => d.isPrefixOf m && m != d
  if !under `JSG.Proofs then
    throwError "axiom audit: no proof module under {base / "JSG" / "Proofs"}"
  if !under `JSG.Tests then
    throwError "axiom audit: no test module under {base / "JSG" / "Tests"}"
  let env ← getEnv
  let unreached := mods.filter fun (m, _) => (env.getModuleIdx? m).isNone
  unless unreached.isEmpty do
    throwError m!"axiom audit: these modules are on disk but not imported, so they would \
      go unaudited: {unreached.toList.map (·.1)}. Import each from lean/JSG/Solution.lean, \
      Tests.lean, Harness.lean or Pilot.lean."
  let mut audited : NameSet := {}
  let mut count : Nat := 0
  let mut defCount : Nat := 0
  let mut rest : Array Name := #[]
  let mut compiled : Array (Name × String) := #[]
  for (m, requireTheorems) in mods do
    let (thms, defs, others, flagged) ← auditModule m requireTheorems
    for n in thms do
      audited := audited.insert n
    count := count + thms.size
    defCount := defCount + defs
    rest := rest ++ others
    compiled := compiled ++ flagged
  unless compiled.isEmpty do
    throwError m!"axiom audit: these declarations' compiled code could differ from what is \
      proved about them, or run while a later module builds: \
      {compiled.toList.map fun (n, why) => m!"{n} {why}"}"
  let mut restAxioms : Array Name := #[]
  for n in rest do
    for a in ← collectAxioms n do
      unless restAxioms.contains a do
        restAxioms := restAxioms.push a
  let restSorted := restAxioms.qsort Name.lt
  unless (beyondThree restSorted).isEmpty do
    throwError m!"axiom audit: declarations without a line of their own depend on \
      {(beyondThree restSorted).toList}"
  logInfo m!"axiom audit: {rest.size} more declarations, internal names included, depend on \
    these axioms together: {restSorted.map MessageData.ofConstName |>.toList}"
  logInfo m!"axiom audit: none of the {count + defCount + rest.size} declarations is unsafe or \
    partial, has @[implemented_by] or @[extern], or runs on import"
  for r in required do
    unless audited.contains r.getId do
      throwError "axiom audit: {r.getId} wasn't among the audited theorems"
  logInfo m!"axiom audit: {count} theorems and {defCount} definitions in {mods.size} modules"

-- Probes for the checks' own tests below. They live here, since no swept module may hold them,
-- and the token scan doesn't read this file.
unsafe def auditProbeUnsafe : Nat := 0
partial def auditProbePartial (n : Nat) : Nat := auditProbePartial n
@[implemented_by auditProbeUnsafe] def auditProbeImplemented : Nat := 0
@[extern "lean_audit_probe"] opaque auditProbeExtern : Nat → Nat
initialize auditProbeInit : Nat ← pure 0
def auditProbeRec : Nat → Nat
  | 0 => 0
  | n + 1 => auditProbeRec n
def auditProbePlain : Nat := 0
theorem auditProbeTheorem : True := trivial

-- The checks' own tests, since no swept module declares anything they catch today.
run_cmd do
  let env ← getEnv
  -- The name filter. A private name is internal, so the audit used to skip it; it gets a line
  -- of its own. An auxiliary name doesn't, and a name written to start with `_`, which the audit
  -- used to skip, is now audited in the one pass for the rest.
  let n := mkPrivateName env `probe
  unless n.isInternal && auditedName n && !auditedName (n ++ `_proof_1) do
    throwError "axiom audit: the filter skips a private name, or gives an auxiliary one a line"
  let underscore := (`JSG).str "_probe"
  let probe : ConstantInfo := .defnInfo
    { name := underscore, levelParams := [], type := mkConst ``Nat, value := mkNatLit 0,
      hints := .opaque, safety := .safe, all := [underscore] }
  unless (auditSplit #[probe]).1.isEmpty && (auditSplit #[probe]).2.map (·.name) == #[underscore] do
    throwError "axiom audit: {underscore} isn't audited in the one pass for the rest"
  -- The axiom checks: a declared axiom is found, and an axiom of Lean's own other than the three
  -- is caught, while the three pass. Lean.ofReduceBool brings Lean.trustCompiler with it.
  let some ax := env.find? ``propext | throwError "axiom audit: no propext"
  let some thm := env.find? ``trivial | throwError "axiom audit: no trivial"
  unless declaredAxiom? #[thm, ax] == some ``propext && declaredAxiom? #[thm] == none do
    throwError "axiom audit: the axiom check misses an axiom, or flags a theorem"
  unless (beyondThree (← collectAxioms ``Lean.ofReduceBool)).contains ``Lean.ofReduceBool &&
      (beyondThree (← collectAxioms ``Classical.em)).isEmpty do
    throwError "axiom audit: the axiom check misses Lean.ofReduceBool, or flags one of the three"
  -- The compiled-code check, on the probes above and on Lean's own declarations, which are
  -- imported, as the swept modules' are. Lean's own files use the module system, which keeps a
  -- plain `initialize` out of what an importer sees, so the imported [init] case here is a
  -- builtin one; the swept modules don't use the module system, so an importer sees all of theirs.
  let why (n : Name) : CommandElabM (Option String) := do
    let some c := (← getEnv).find? n | throwError "axiom audit: no {n}"
    return compiledAway? (← getEnv) c
  for n in [``auditProbeUnsafe, (``auditProbePartial).str "_unsafe_rec", ``auditProbeImplemented,
      ``auditProbeExtern, ``auditProbeInit, ``Array.foldlMUnsafe, ``Array.foldlM, ``Nat.add,
      ``Lean.Compiler.implementedByAttr] do
    if (← why n).isNone then
      throwError "axiom audit: the compiled-code check misses {n}"
  for n in [``auditProbePlain, ``auditProbeTheorem, ``auditProbeRec,
      (``auditProbeRec).str "_unsafe_rec", ``trivial] do
    if let some w := (← why n) then
      throwError "axiom audit: the compiled-code check flags {n}, which {w}"

#print axioms JSG.Tests.smoke
#print axioms JSG.combine_comm

#audit_sweep JSG.Tests.smoke JSG.combine_comm
