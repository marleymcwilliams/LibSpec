import JSG.Solution
import JSG.Tests
import JSG.Harness
import JSG.Pilot

/-!
Axiom audit, run by `scripts/check.sh`.
The script fails if anything audited here depends on an axiom other than `propext`,
`Classical.choice` or `Quot.sound` (including `sorryAx`).

`#audit_sweep` audits every theorem and definition in every module it finds on disk under
`JSG/Proofs/`, `JSG/Lemmas/`, `JSG/Tests/`, `JSG/Harness/` and `JSG/Pilot/`, so a new
proof, lemma, test, harness or pilot module is audited without anyone editing this file. It
leaves out the Comparator fixtures in `JSG/Tests/Comparator/`, which can't be imported
together: the challenge, the solution and the mutant each declare `double_eq`. It reaches
the modules through four roots: `JSG.Solution`, which imports every proof file (and so the
lemmas they use), `JSG.Tests`, which imports every test file, `JSG.Harness`, which imports
every harness file, and `JSG.Pilot`, which imports every pilot file. It fails, and this file
doesn't compile, if
- a module on disk isn't imported through those roots;
- a module it sweeps declares an axiom, in whatever syntax;
- a proof, lemma or test module declares no public theorem;
- it finds no proof module or no test module;
- a theorem named after it wasn't among those it audited.

A harness or pilot module holds the executable gate's code or data, so it may declare no
theorem. Every theorem and definition it declares is audited like the rest.

Private theorems and definitions are audited too, including those Lean generates as private
ones, such as a match's equations. Only declarations with internal names are left out.

The sweep's last line counts the theorems and definitions it audited. `scripts/check.sh`
fails unless the output has a line for each of them, and for each `#print axioms` below.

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

/-- The modules on disk under `base/JSG/dir`, sorted, skipping directories named `skip`. -/
def auditModulesOnDisk (base : System.FilePath) (dir : String) (skip : Option String := none) :
    IO (Array Name) := do
  let root := base / "JSG" / dir
  unless ← root.isDir do return #[]
  let files ← root.walkDir (enter := fun d => pure (d.fileName != skip))
  return files.filter (·.extension == some "lean") |>.map (auditModuleName base)
    |>.qsort Name.lt

/-- Whether the audit covers a declaration: every one with a name of its own, `private` ones
    included, but not the auxiliary ones Lean generates with internal names. A private name,
    `_private.<module>.0.<name>`, is internal too, so it's read as `<name>`. -/
def auditedName (n : Name) : Bool :=
  !((privateToUserName? n).getD n).isInternal

/-- The first axiom among a module's declarations, if any. A swept module may declare none,
    so no syntax that `scripts/check.sh`'s token scan misses can hide one. -/
def declaredAxiom? (cs : Array ConstantInfo) : Option Name :=
  cs.findSome? fun
    | .axiomInfo a => some a.name
    | _ => none

/-- Prints `#print axioms`, in the same format, for every theorem and definition module `m`
    declares, and returns the theorems' names and how many definitions it audited. Fails if
    `m` isn't imported, if it declares an axiom, or if it declares no public theorem and
    `requireTheorems` is set. -/
def auditModule (m : Name) (requireTheorems : Bool := true) :
    CommandElabM (Array Name × Nat) := do
  let env ← getEnv
  let some idx := env.getModuleIdx? m
    | throwError "axiom audit: {m} is not imported"
  let some data := env.header.moduleData[idx]?
    | throwError "axiom audit: no module data for {m}"
  if let some a := declaredAxiom? data.constants then
    throwError "axiom audit: {m} declares the axiom {a}"
  let thms := data.constants.filterMap fun
    | .thmInfo t => if auditedName t.name then some t.name else none
    | _ => none
  let defs := data.constants.filterMap fun
    | .defnInfo d => if auditedName d.name then some d.name else none
    | .opaqueInfo d => if auditedName d.name then some d.name else none
    | _ => none
  -- It must still declare a public theorem: Lean generates private theorems too, such as a
  -- match's equations, so those don't count here.
  let hasPublic := data.constants.any fun
    | .thmInfo t => !t.name.isInternal
    | _ => false
  if !hasPublic && requireTheorems then
    throwError "axiom audit: {m} declares no theorems"
  for n in thms ++ defs do
    let axioms ← collectAxioms n
    if axioms.isEmpty then
      logInfo m!"'{n}' does not depend on any axioms"
    else
      logInfo m!"'{n}' depends on axioms: {axioms.qsort Name.lt |>.map MessageData.ofConstName |>.toList}"
  return (thms, defs.size)

/-- Audits every theorem and definition in every proof, lemma, test, harness and pilot module
    on disk (see the module docstring). Each name after it must be among the audited
    theorems. -/
elab "#audit_sweep" required:ident* : command => do
  let base := (System.FilePath.mk (← getFileName)).parent.getD "."
  let proofs ← auditModulesOnDisk base "Proofs"
  let lemmas ← auditModulesOnDisk base "Lemmas"
  let tests ← auditModulesOnDisk base "Tests" (skip := some "Comparator")
  let harness ← auditModulesOnDisk base "Harness"
  let pilot ← auditModulesOnDisk base "Pilot"
  if proofs.isEmpty then
    throwError "axiom audit: no proof module under {base / "JSG" / "Proofs"}"
  if tests.isEmpty then
    throwError "axiom audit: no test module under {base / "JSG" / "Tests"}"
  let env ← getEnv
  let root (m : Name) : String :=
    if (`JSG.Tests).isPrefixOf m then "lean/JSG/Tests.lean"
    else if (`JSG.Harness).isPrefixOf m then "lean/JSG/Harness.lean"
    else if (`JSG.Pilot).isPrefixOf m then "lean/JSG/Pilot.lean"
    else "lean/JSG/Solution.lean"
  let unreached := (proofs ++ lemmas ++ tests ++ harness ++ pilot).filter fun m =>
    (env.getModuleIdx? m).isNone
  unless unreached.isEmpty do
    throwError m!"axiom audit: these modules are on disk but not imported, so they would \
      go unaudited: {unreached.toList.map fun m => s!"{m} (import it from {root m})"}"
  let mut audited : NameSet := {}
  let mut count : Nat := 0
  let mut defCount : Nat := 0
  for m in proofs ++ lemmas ++ tests do
    let (thms, defs) ← auditModule m
    for n in thms do
      audited := audited.insert n
      count := count + 1
    defCount := defCount + defs
  for m in harness ++ pilot do
    let (thms, defs) ← auditModule m (requireTheorems := false)
    for n in thms do
      audited := audited.insert n
      count := count + 1
    defCount := defCount + defs
  for r in required do
    unless audited.contains r.getId do
      throwError "axiom audit: {r.getId} wasn't among the audited theorems"
  let swept := proofs ++ lemmas ++ tests ++ harness ++ pilot
  logInfo m!"axiom audit: {count} theorems and {defCount} definitions in {swept.size} modules"

-- The two filters' own tests, since no swept module declares anything private, or an axiom,
-- today. A private name is internal, so the audit used to skip it.
run_cmd do
  let n := mkPrivateName (← getEnv) `probe
  unless n.isInternal && auditedName n && !auditedName (n ++ `_proof_1) do
    throwError "axiom audit: the filter skips a private name, or audits an auxiliary one"
  let some ax := (← getEnv).find? `propext | throwError "axiom audit: no propext"
  let some thm := (← getEnv).find? `trivial | throwError "axiom audit: no trivial"
  unless declaredAxiom? #[thm, ax] == some `propext && declaredAxiom? #[thm] == none do
    throwError "axiom audit: the axiom check misses an axiom, or flags a theorem"

#print axioms JSG.Tests.smoke
#print axioms JSG.combine_comm

#audit_sweep JSG.Tests.smoke JSG.combine_comm
