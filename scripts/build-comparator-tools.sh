#!/usr/bin/env bash
# Builds Comparator's tools into <dest>/bin: comparator, lean4export and landrun, and with
# --with-nanoda also nanoda_bin, the nanoda kernel the full-strength run enables.
# comparator is pinned to its v4.34.0 tag, whose manifest pins lean4export v4.34.0.
# Both Lean tools are built with this repo's lean-toolchain: lean4export reads our
# .olean files, which load only under the exact Lean version that wrote them.
# landrun is built with the Go pinned below, which this script downloads and checks against
# its SHA-256, and nanoda with the Rust pinned below. The pins are in this file so that the
# tools' cache key, a hash of it, changes with them.
# Needs git, curl and elan, and rustup for nanoda. Linux on x86-64 only (landrun uses Landlock,
# and the Go download is for that platform).
set -euo pipefail

COMPARATOR_REV=d03acab154d269c06e60e4de7e4cc85deebff94b # tag v4.34.0, patched below
LANDRUN_REV=811cfff51ceaf3d9843708aa6d22e9b84ccac8b4    # main, 2026-10-13
NANODA_REV=d0a02cc5defadd683f62f9d078f41688314fa31f     # master, 2026-10-27 (0.4.30), patched below
GO_VERSION=1.27.4                                       # landrun's go.mod asks for 1.24.0 or later
# The SHA-256 of go$GO_VERSION.linux-amd64.tar.gz, as https://go.dev/dl/ lists it.
GO_SHA256=7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840
RUST_VERSION=1.100.1

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="${1:?usage: build-comparator-tools.sh <dest> [--with-nanoda]}"
with_nanoda="${2:-}"
src="$(mktemp -d)"
trap 'rm -rf "$src"' EXIT
mkdir -p "$dest/bin"

git clone -q https://github.com/leanprover/comparator "$src/comparator"
git -C "$src/comparator" checkout -q "$COMPARATOR_REV"
# Our two changes to Comparator, as one patch, in this script so that the tools' cache key, a hash
# of this file, changes with them (guide/EXECUTABLE_GATE.md §4). Neither changes a check:
# - its sandboxed `lake build` may see LEAN_NUM_THREADS. Landrun omits a variable that isn't set,
#   so a run that doesn't set it is unchanged. It changes only how many Lean processes a build
#   runs at once;
# - with COMPARATOR_VERDICT_FILE set, it writes its verdict there as JSON once its sandboxed
#   children have exited: how it ended, at which stage, and how each kernel's run ended. Its
#   sandboxed builds print into its log, so scripts/pilot_shard.py grades from this file instead.
#   Lean's kernel running out of a resource, which replay reports as an error, is recorded as
#   that, not as a refusal. With the variable unset, it writes nothing, and its output and exit
#   codes are as before.
git -C "$src/comparator" apply - <<'PATCH'
--- a/Main.lean
+++ b/Main.lean
@@ -21,6 +21,7 @@ structure Context where
   whichLandrun : String
   whichLean4Export : String
   externalKernels : (Std.TreeMap String (Array String))
+  verdictFile? : Option System.FilePath := none

 abbrev M := ReaderT Context IO

@@ -60,6 +61,55 @@ def getLeanPrefix : M System.FilePath := do return (← read).leanPrefix
 @[inline]
 def getGitLocation : M System.FilePath := do return (← read).gitLocation

+/-- How one external kernel's run ended. -/
+inductive KernelRun where
+  | accepted
+  | exited (code : UInt32)
+  | error
+
+/-- The messages Lean's kernel gives when it runs out of a resource rather than refusing a
+declaration, built with the call replay uses, so they are this Lean's exact words. -/
+def kernelResourceMessages : IO (List String) :=
+  [Lean.Kernel.Exception.deterministicTimeout, .excessiveMemory, .deepRecursion, .interrupted].mapM
+    fun ex => (ex.toMessageData {}).toString
+
+/-- Whether Lean's kernel ran out of a resource rather than refusing. Replay wraps the kernel's
+message in "while replaying declaration" lines, so the kernel's own message is the last line, and
+each resource message is a single line. -/
+def isKernelResourceError (error : String) : IO Bool := do
+  return (← kernelResourceMessages).contains ((error.splitOn "\n").getLastD "")
+
+/-- Writes Comparator's verdict to `COMPARATOR_VERDICT_FILE`, if it is set: a JSON object of
+fixed words, names from the config and exit codes, never anything a checked build wrote.
+Comparator writes it only once its sandboxed children have exited, through a temporary file and a
+rename, so the file is never open while they run. -/
+def writeVerdict (outcome stage : String) (leanKernel : String := "not_run")
+    (kernels : Array (String × KernelRun) := #[]) : M Unit := do
+  let some path := (← read).verdictFile? | return
+  let ext := kernels.map fun (name, run) => Lean.Json.mkObj <|
+    [("name", Lean.Json.str name)] ++ match run with
+    | .accepted => [("status", Lean.Json.str "accepted"), ("exit_code", Lean.toJson (0 : Nat))]
+    | .exited code => [("status", Lean.Json.str "exited"), ("exit_code", Lean.toJson code.toNat)]
+    | .error => [("status", Lean.Json.str "error")]
+  let verdict := Lean.Json.mkObj [
+    ("version", Lean.toJson (1 : Nat)),
+    ("challenge_module", Lean.Json.str ((← getChallengeModule).toString (escape := false))),
+    ("solution_module", Lean.Json.str ((← getSolutionModule).toString (escape := false))),
+    ("outcome", Lean.Json.str outcome),
+    ("stage", Lean.Json.str stage),
+    ("lean_kernel", Lean.Json.str leanKernel),
+    ("external_kernels", Lean.Json.arr ext)
+  ]
+  let tmp := System.FilePath.mk (path.toString ++ ".tmp")
+  IO.FS.writeFile tmp (verdict.compress ++ "\n")
+  IO.FS.rename tmp path
+
+/-- Runs one stage of building and exporting; if it fails, the verdict says which. -/
+def atStage (stage : String) (x : M α) : M α :=
+  tryCatch x fun e => do
+    writeVerdict "build_error" stage
+    throw e
+
 def queryGitLocation : IO System.FilePath := do
   let out ← IO.Process.run {
     cmd := "which",
@@ -124,7 +174,7 @@ def safeLakeBuild (target : Lean.Name) : M Unit := do
   runSandBoxed {
     cmd := "lake",
     args := #["build", target.toString],
-    envPass := #["PATH", "HOME", "LEAN_ABORT_ON_PANIC"]
+    envPass := #["PATH", "HOME", "LEAN_ABORT_ON_PANIC", "LEAN_NUM_THREADS"]
     envOverride := #[("LEAN_ABORT_ON_PANIC", some "1")]
     readablePaths := #[projectDir]
     writablePaths := #[dotLakeDir]
@@ -150,7 +200,7 @@ def safeExport (module : Lean.Name) (decls : Array Lean.Name) : M String := do
   }

 def runExternalKernel (kernelName : String) (kernelCommand : Array String)
-    (solutionExport : String) : M (Option String) := do
+    (solutionExport : String) : M (Option String × KernelRun) := do
   IO.println s!"Running {kernelName} kernel on solution"
   -- just always put out a nanoda-like config file for now
   IO.FS.withTempFile fun configHandle configPath => do
@@ -197,13 +247,13 @@ def runExternalKernel (kernelName : String) (kernelCommand : Array String)
       let ret ← proc.wait
       if ret != 0 then
         IO.println s!"{kernelName} kernel rejected the solution"
-        return some s!"{kernelName} exited with {ret}"
+        return (some s!"{kernelName} exited with {ret}", .exited ret)
       else
         IO.println s!"{kernelName} kernel accepts the solution"
-        return none
+        return (none, .accepted)
     catch e => do
       IO.println s!"Error while interacting with {kernelName} kernel"
-      return some s!"Error while interacting with {kernelName} kernel: {e.toString}"
+      return (some s!"Error while interacting with {kernelName} kernel: {e.toString}", .error)
 where
   isNanodaKernel (kernelName : String) : Bool :=
     -- TODO: get rid of this heuristic
@@ -287,17 +337,50 @@ def stringStream (s : String) : BaseIO IO.FS.Stream := do

 def verifyMatch (challengeExport : String) (solutionExport : String) :
     M Unit := do
-  let challenge ← Export.parseStream (← stringStream challengeExport)
-  let solution ← Export.parseStream (← stringStream solutionExport)
+  let challenge ← atStage "parse" <| Export.parseStream (← stringStream challengeExport)
+  let solution ← atStage "parse" <| Export.parseStream (← stringStream solutionExport)
   let theoremNames ← getTheoremNames
   let definitionNames ← getDefinitionNames
   let targets := (← getTheoremNames) ++ (← getLegalAxioms)
-  IO.ofExcept <| Comparator.compareAt challenge solution targets definitionNames (← primitiveTargets)
-  IO.ofExcept <| Comparator.checkAxioms solution theoremNames definitionNames (← getLegalAxioms)
+  match Comparator.compareAt challenge solution targets definitionNames (← primitiveTargets) with
+  | .ok _ => pure ()
+  | .error e =>
+    writeVerdict "rejected" "compare"
+    throw <| IO.userError e
+  match Comparator.checkAxioms solution theoremNames definitionNames (← getLegalAxioms) with
+  | .ok _ => pure ()
+  | .error e =>
+    writeVerdict "rejected" "axioms"
+    throw <| IO.userError e
   let mut result := none
+  let mut runs : Array (String × KernelRun) := #[]
   for (kernelName, kernelCommand) in ← getExternalKernels do
-    result := result <|> (← runExternalKernel kernelName kernelCommand solutionExport)
-  result := result <|> (← runBuiltinKernel solution)
+    let (error?, run) ← runExternalKernel kernelName kernelCommand solutionExport
+    result := result <|> error?
+    runs := runs.push (kernelName, run)
+  let leanError? ← runBuiltinKernel solution
+  result := result <|> leanError?
+  -- Lean's kernel refuses, accepts, or runs out of a resource, which is no refusal.
+  let resource ← match leanError? with
+    | some e => isKernelResourceError e
+    | none => pure false
+  let leanKernel :=
+    if leanError?.isNone then "accepted" else if resource then "resource" else "rejected"
+  let externalAccept := runs.all fun
+    | (_, .accepted) => true
+    | _ => false
+  -- An external kernel that couldn't run, or was killed, has refused nothing.
+  let externalBroken := runs.any fun
+    | (_, .error) => true
+    | (_, .exited code) => code == 137
+    | _ => false
+  let outcome :=
+    if leanKernel == "rejected" then "rejected"
+    else if leanKernel == "resource" then "kernel_error"
+    else if externalAccept then "accepted"
+    else if externalBroken then "kernel_error"
+    else "kernels_disagree"
+  writeVerdict outcome (if outcome == "accepted" then "complete" else "kernels") leanKernel runs
   if let some error := result then
     throw <| IO.userError error

@@ -306,12 +389,12 @@ def compareIt : M Unit := do
     ++ (← primitiveTargets) ++ (← getDefinitionNames)

   let challengeModule ← getChallengeModule
-  safeLakeBuild challengeModule
-  let challengeExport ← safeExport challengeModule exportTargets
+  atStage "build_challenge" <| safeLakeBuild challengeModule
+  let challengeExport ← atStage "export_challenge" <| safeExport challengeModule exportTargets

   let solutionModule ← getSolutionModule
-  safeLakeBuild solutionModule
-  let solutionExport ← safeExport solutionModule exportTargets
+  atStage "build_solution" <| safeLakeBuild solutionModule
+  let solutionExport ← atStage "export_solution" <| safeExport solutionModule exportTargets

   verifyMatch challengeExport solutionExport

@@ -336,6 +419,7 @@ def M.run (x : M α) (cfg : Config) : IO α := do
   let mut externalKernels := cfg.external_kernels?.getD {}
   let defaultNanoda := "nanoda_bin"
   let nanodaOverride? ← IO.getEnv "COMPARATOR_NANODA"
+  let verdictFile? := (← IO.getEnv "COMPARATOR_VERDICT_FILE").filter (!·.isEmpty) |>.map System.FilePath.mk

   if cfg.enable_nanoda?.getD false && !externalKernels.isEmpty then
     throw <| .userError "Cannot use enable_nanoda and an external kernel list at the same time, register nanoda in the list instead."
@@ -362,6 +446,7 @@ def M.run (x : M α) (cfg : Config) : IO α := do
     whichLean4Export := whichLean4Export,
     whichLandrun := whichLandrun,
     externalKernels := externalKernels
+    verdictFile? := verdictFile?
   }

 end Comparator
PATCH
git -C "$src/comparator" diff
cp "$root/lean/lean-toolchain" "$src/comparator/lean-toolchain"
(cd "$src/comparator" && lake build lean4export comparator)
cp "$src/comparator/.lake/build/bin/comparator" "$dest/bin/"
cp "$src/comparator/.lake/packages/lean4export/.lake/build/bin/lean4export" "$dest/bin/"

# Go, at the pinned version, and only if its download has the SHA-256 above. With
# GOTOOLCHAIN=local, go never fetches another version for landrun.
curl -sSfL --retry 5 -o "$src/go.tar.gz" "https://go.dev/dl/go$GO_VERSION.linux-amd64.tar.gz"
echo "$GO_SHA256  $src/go.tar.gz" | sha256sum -c --quiet -
tar -xzf "$src/go.tar.gz" -C "$src"
export GOROOT="$src/go" GOTOOLCHAIN=local PATH="$src/go/bin:$PATH"
go version

git clone -q https://github.com/Zouuup/landrun "$src/landrun"
git -C "$src/landrun" checkout -q "$LANDRUN_REV"
(cd "$src/landrun" && go build -o "$dest/bin/landrun" ./cmd/landrun)

if [ "$with_nanoda" = "--with-nanoda" ]; then
  git clone -q https://github.com/ammkrn/nanoda_lib "$src/nanoda"
  git -C "$src/nanoda" checkout -q "$NANODA_REV"
  # Our one change to nanoda: its checking threads' stack, from 16 MiB to 1 GiB. It changes no
  # check, only how deep the checker can recurse before it aborts (guide/EXECUTABLE_GATE.md §4).
  # It's in this script so that the tools' cache key, a hash of this file, changes with it.
  git -C "$src/nanoda" apply - <<'PATCH'
--- a/src/lib.rs
+++ b/src/lib.rs
@@ -20,4 +20,4 @@
 pub mod unique_hasher;
 pub mod util;

-pub(crate) const STACK_SIZE: usize = 16_777_216;
+pub(crate) const STACK_SIZE: usize = 1_073_741_824;
PATCH
  git -C "$src/nanoda" diff
  rustup toolchain install "$RUST_VERSION" --profile minimal
  (cd "$src/nanoda" && cargo "+$RUST_VERSION" build --release --locked)
  cp "$src/nanoda/target/release/nanoda_bin" "$dest/bin/"
elif [ -n "$with_nanoda" ]; then
  echo "unknown option: $with_nanoda" >&2
  exit 2
fi

ls -l "$dest/bin"
