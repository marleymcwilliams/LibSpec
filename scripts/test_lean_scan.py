"""Tests of scripts/lean_scan.py, which scripts/check.sh runs beside the pilot's tests: each
forbidden form in a sample line is caught, each clean line passes, the generated files' strings
are read as Lean reads them, and the files it reads are the ones git lists. They need no Lean and
no network. Run them with `python3 -B`, so that importing the scan leaves no bytecode.
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lean_scan as ls  # noqa: E402

failed = False


def check(label, got, want):
    global failed
    if got == want:
        print(f"ok: {label}")
    else:
        print(f"FAIL: {label}: expected {want!r}, got {got!r}")
        failed = True


ANY = "lean/JSG/Tests/Sample.lean"  # a file the scan reads whole, as text
GEN = "lean/JSG/Pilot/Catalogue.lean"
# A permanent link that scripts/check-links.py checks too, as lean/JSG/Tests/Mutants.lean cites it.
PERMALINK = "https://github.com/marleymcwilliams/LibSpec/blob/3b481d5e951bb30300195598e9dada5a753ab61c/guide/ROADMAP.md"


def rules(text, path=ANY):
    """The rules the scan says text breaks, in that file."""
    return sorted({n for _, n, _, _ in ls.scan(path, text)})


def misses(lines, path=ANY):
    return [line for line in lines if not ls.scan(path, line + "\n")]


def flags(lines, path=ANY):
    return [(line, [w for _, _, w, _ in ls.scan(path, line + "\n")]) for line in lines
            if ls.scan(path, line + "\n")]


# Today's rules, from check.sh's grep scan: its ten forbidden lines and three clean ones.
TODAY = ["axiom a : False", "  private axiom a : False", "@[simp] axiom a : False",
         "@[instance] protected noncomputable axiom a : False", "unsafe def f : Nat := 0",
         "@[implemented_by g] def f : Nat := 0", '@[extern "f"] opaque f : Nat',
         "theorem t : True := sorry", "example : 1 = 1 := by native_decide",
         "example : 1 = 1 := by decide  +native"]
check("each of the ten lines the grep scan caught is caught", misses(TODAY), [])

# 1. Code that runs while Lean elaborates.
RULE_1 = ["run_cmd pure ()", "run_elab pure ()", "run_meta pure ()",
          "initialize pure ()", "builtin_initialize pure ()",
          'elab "x" : term => pure default', "elab_rules : term | _ => pure default",
          'macro "x" : term => `(1)', "macro_rules | `(x) => `(1)", 'syntax "x" : term',
          "declare_syntax_cat foo", 'notation "x" => 1', 'infix:65 " +* " => f',
          'infixl:65 " +* " => f', 'infixr:65 " +* " => f', 'prefix:max "~" => f',
          'postfix:max "!" => f', "simproc foo (f _) := fun _ => pure .continue",
          "dsimproc foo (f _) := fun _ => pure .continue",
          "example : True := by run_tac pure ()", "example : Nat := by_elab pure (mkNatLit 1)",
          "#eval 1", "#guard true", "#exit", "#print axioms foo",
          # found by looking through Lean's and the pinned packages' syntax
          'notation3 "x" => 1', "binder_predicate x \" > \" y:term => `($x > $y)",
          'def s := include_str "f"', "def f : IO Unit := do idbg x", "test_extern Nat.add 1 2",
          "show_panel_widgets [w]", "example : True := by with_panel_widgets [w]; trivial",
          "def w := mk_rpc_widget% f", "example : 2 = 2 := eval% 1 + 1",
          'example : True := by success_if_fail_with_msg "m" fail; trivial',
          "example := by pi_lower_bound [1]", "example := by pi_upper_bound [1]",
          'lrat_proof foo "p cnf 1 1" "0"', 'example := from_lrat "c" "l"',
          "example : Nat := by_elabq pure q(1)", "example : True := by run_tacq pure ()",
          "example : True := by aesop", "example : True := by aesop (add safe tactic t)",
          "example : 1 <= 2 := by polyrith", "example : x = x := by bv_decide",
          'example := by bv_check "f"', "register_option foo : Bool := {}",
          "register_simp_attr foo", "declare_aesop_rule_sets [R]",
          "builtin_simproc x (_) := fun _ => pure .continue",
          "example : x <= y := by linarith (config := {})",
          "example : x <= y := by linarith (oracle := o)",
          "example : x <= y := by linarith (preprocessors := [p])",
          "example : x <= y := by nlinarith (discharger := t)",
          # Lake's: an import of it, and the syntax that evaluates code from the file
          "import Lake", "public import Lake.DSL", "meta import Lake", "import all Lake",
          "def x : Nat := run_io (pure 1)", "meta if true then",
          'def v : StdVer := eval_ver% "1.0.0"', 'def v : StdVer := v!"1.0.0"',
          'require mathlib @ "1.0.0"',
          # the same past what a plain regular expression would see
          "import «Lake».DSL", "import /- a -/ Lake.DSL.Meta", "import LakeMain",
          "import lake", "public meta import Lake.Util.OpaqueType", "import all/- a -/Lake",
          "meta -- a\n  if true then", "meta /- /- a -/ -/ if true then",
          "example : 2 = 2 := eval%1 + 1"]
check(f"each of {len(RULE_1)} commands, imports, terms and tactics that run code is caught",
      misses(RULE_1), [])

# 2. Ways around the kernel or the compiler.
RULE_2 = ["partial def f : Nat -> Nat := f", "example : 1 = 1 := by decide (native := true)",
          "theorem t : 1 = 1 := Lean.ofReduceBool _ _ rfl", "theorem t := Lean.ofReduceNat",
          "def b := Lean.reduceBool true", "def n := Lean.reduceNat 1", "axiom trustCompiler",
          "set_option debug.skipKernelTC true in", "def e := mkSorry", "#check Lean.setImplementedBy",
          "def d := addDecl", "def d := addAndCompile", "def d := setEnv", "def d := modifyEnv",
          "theorem t : False := sorryAx _ false", 'example := f ""sorryAx""',
          'example := f "sorryAx""', "def c := unsafeCast", "def p := ptrAddrUnsafe",
          "  axiom\n    a : False",
          # Lake's macros that declare an axiom or unsafe code under other names
          "hydrate_opaque_type OpaqueT T", "family_def foo : Fam 0 := Nat",
          "data_type foo : Nat", "facet_data module foo : Nat", "package_data foo : Nat",
          "module_data foo : Nat", "library_data foo : Nat", "custom_data pkg tgt : Nat"]
check(f"each of {len(RULE_2)} ways around the kernel or the compiler is caught",
      misses(RULE_2), [])
check("decide on one line and +native on the next is caught",
      rules("example : 1 = 1 := by\n  decide\n    +native\n"), [2])

# 3. Attributes and options.
RULE_3 = ["@[simp] theorem t : True := trivial", "@[ext, simp] structure S where",
          "@[ext 100] structure S where", "attribute [simp] foo", "attribute [ext] S",
          "set_option maxHeartbeats 0 in"]
check(f"each of {len(RULE_3)} attributes and options is caught", misses(RULE_3), [])

# 4. Characters that can hide what a line says.
HIDING = {"a tab": 0x9, "a carriage return": 0xD, "a right-to-left override": 0x202E,
          "a zero-width space": 0x200B, "a byte-order mark": 0xFEFF, "a surrogate": 0xD800,
          "a private-use character": 0xE000, "an unassigned code point": 0x0378,
          "a line separator": 0x2028, "a paragraph separator": 0x2029,
          "a Cyrillic letter": 0x0430, "a combining Cyrillic mark": 0x0483}
check("each of %d characters that can hide what a line says is caught, outside strings and in "
      "a generated file's" % len(HIDING),
      {k: (rules(f"def f{chr(c)}x := 1\n"), rules(f'def t := ["a{chr(c)}b"]\n', GEN))
       for k, c in HIDING.items()},
      {k: ([4], [4]) for k in HIDING})
check("a hidden character is reported as <U+XXXX>, not printed",
      [e for _, _, _, e in ls.scan(ANY, f"def f{chr(0x202E)}x := 1\n")], ["def f<U+202E>x := 1"])

# Clean lines.
CLEAN = ["@[ext] structure S where", "theorem t : True := trivial",
         "-- it permits an axiom beyond the three", "def axiomatic : Nat := 1", "#[1, 2]",
         "instance : Inhabited S := ⟨⟩", "theorem t (θ : Nat) : θ = θ := rfl",
         'def x := threeAxioms ++ ["sorryAx"]',
         "example : 1 = 1 := by decide +kernel", "example : x <= y := by nlinarith [sq_nonneg x]",
         "/-! ## 3. Loader: safety and progress -/", "-- before Comparator did (#83)",
         "def PartialAnything := 1", "theorem t (h : a \\ b = c) : True := trivial",
         "import JSG.Lake", "import Lakeside", "theorem metaIf : True := trivial",
         "-- what a lakefile requires"]
check(f"each of {len(CLEAN)} clean lines passes", flags(CLEAN), [])

# The exceptions are narrow.
check("sorry passes in Statements.lean only, and the other rules still apply there",
      (rules("theorem t : True := by sorry\n", ls.STATEMENTS), rules("theorem t := by sorry\n"),
       rules("#eval 1\n", ls.STATEMENTS), rules("theorem t := sorryAx _ false\n", ls.STATEMENTS)),
      ([], [2], [1], [2]))

# A link's anchor is a # command to the scan. Lean reads a link in code as a syntax error, then
# carries on at the next command it can parse, here #eval _x. The line is built here, since
# the links check would fail on its path.
CODE_LINK = PERMALINK.split("/guide/")[0] + "/a#eval_x"
check("a permanent link with an anchor is caught, as code and in a comment",
      (rules(CODE_LINK + "\n"), rules(f"-- {PERMALINK}#phase-2-freeze-the-statements\n")),
      ([1], [1]))

# A file named lakefile.lean: Lake runs it, and reads it in place of lean/lakefile.toml.
check("a file named lakefile.lean fails whatever it holds, anywhere under lean/ and in any "
      "case, and only that name",
      [rules(text, path) for path, text in
       [("lean/lakefile.lean", ""), ("lean/lakefile.lean", "def a := 1\n"),
        ("lean/JSG/LakeFile.LEAN", "-- nothing\n"), ("lean/JSG/NoLakefile.lean", "def a := 1\n")]],
      [[1], [1], [1], []])

# The generated files: their strings are left out, read as Lean reads them.
BASE = """-- Generated by pilot/to_lean.py from pilot/data/catalogue.json. Don't edit it by hand.
import JSG.Pilot.Core

/-!
The pilot's catalogue, of 2 manuscripts at `7ef5c0c`.
-/

namespace JSG.Pilot.Catalogue

/-- Each manuscript's title, in order. -/
def titles : List String :=
  ["From partial permutation information to Fourier bounds",
   "Almost-everywhere convergence in $L\\\\log L$, and a \\"quoted\\" title -- with /- marks -/"]

def families : List (Option String) :=
  [some "005", none]

def note : String :=
  "a long note " ++
  "in two pieces"

end JSG.Pilot.Catalogue
"""
check("a generated file's strings may hold words the rules forbid, escaped quotes and "
      "backslashes, and comment marks", rules(BASE, GEN), [])
check("the same file anywhere else fails on what its strings hold", rules(BASE), [2])

DESYNC = ['/- " -/ run_cmd x -- "', '"\\"" run_cmd x', 'r"\\" run_cmd x "',
          "'\"' run_cmd x \"", 's!"{x}" run_cmd x', '"opens here\nand closes" run_cmd x']
check("run_cmd is caught in each of %d lines that could move where a string starts or ends"
      % len(DESYNC),
      [any("run_cmd" in w for _, _, w, _ in ls.scan(GEN, BASE + line + "\n")) for line in DESYNC],
      [True] * len(DESYNC))
ODD = {"an escape other than \\\\ and \\\"": 'def t := ["a\\nb"]',
       "a hex escape": 'def t := ["\\x22"]', "a unicode escape": 'def t := ["\\u{22}"]',
       "a character literal": "def c := 'a'", "a prime": "def c' := 1",
       "a name in guillemets": 'def «"» := 1',
       "an interpolated string, written without !": 'def e := throwError "{" -- "}" #eval 1',
       "a string after a name ending in some": 'def t := handsome "x"',
       "a comment mark right after a symbol": "def t := x <-- y",
       "a string that never ends": 'def t := ["a',
       "a comment that never ends": "/- open"}
check("a generated file fails on each of %d forms that could move where a string or comment "
      "starts or ends" % len(ODD),
      {k: rules(BASE + v + "\n", GEN) != [] for k, v in ODD.items()}, {k: True for k in ODD})

# 5. Gate.lean declares only def main.
GATE = '''import JSG.Harness.Main
import JSG.Pilot.Words

/-!
The harness, where the axiom audit and the token scan reach its commands.
-/

def main (args : List String) : IO UInt32 :=
  match args with
  | ["pilot"] => do
    IO.print JSG.Pilot.firstReport
    pure 0
  | ["pilot", "catalogue"] => do
    IO.print JSG.Pilot.catalogueReport
    pure 0
  | _ => JSG.Harness.run args
'''
check("Gate.lean with imports, comments and def main passes", rules(GATE, ls.GATE), [])
GATE_MORE = {"a theorem": "theorem extra : True := trivial",
             "an instance": 'instance : ToString Nat := ⟨fun _ => ""⟩',
             "a second def": "def helper : Nat := 1",
             "an axiom after main's last line": "  | _ => pure 1 axiom bad : False",
             "a string after a name": '  | _ => IO.println "x"'}
check("Gate.lean fails on each of %d additions" % len(GATE_MORE),
      {k: 5 in rules(GATE + v + "\n", ls.GATE) for k, v in GATE_MORE.items()},
      {k: True for k in GATE_MORE})
check("Gate.lean fails without def main, or with def main only in a comment",
      (5 in rules(GATE.replace("def main", "def mainly"), ls.GATE),
       5 in rules(GATE.replace("def main", "/- def main -/ def run"), ls.GATE)), (True, True))

# The files it reads: lean/'s .lean files as git lists them, less AxiomAudit and ComparatorTargets.
tmp = tempfile.mkdtemp()
try:
    def write(path, text):
        full = os.path.join(tmp, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def git(*args):
        subprocess.run(["git", "-C", tmp] + list(args), check=True, capture_output=True)

    git("init", "-q")
    for p in ["lean/A.lean", "lean/sub/B.lean", "lean/AxiomAudit.lean",
              "lean/ComparatorTargets.lean", "lean/notes.txt", "other/E.lean", "lean/.gitignore"]:
        write(p, "D.lean\n" if p.endswith(".gitignore") else "def a := 1\n")
    git("add", "-A")
    write("lean/C.lean", "def c := 1\n")
    write("lean/D.lean", "run_cmd pure ()\n")
    check("it reads lean/'s .lean files, tracked or untracked, and leaves out ignored ones, "
          "AxiomAudit.lean, ComparatorTargets.lean and files outside lean/",
          ls.lean_files(tmp), ["lean/A.lean", "lean/C.lean", "lean/sub/B.lean"])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        clean = ls.main(["lean_scan.py", tmp])
    write("lean/C.lean", "def c := 1\n#eval c\n")
    with contextlib.redirect_stdout(out):
        dirty = ls.main(["lean_scan.py", tmp])
    check("it exits 0 on clean files, and 1 naming the file and line of a forbidden form",
          (clean, dirty, "FAIL: lean/C.lean:2: rule 1, a # command" in out.getvalue()),
          (0, 1, True))
    write("lean/C.lean", "def c := 1\n")
    write("lean/sub/LakeFile.LEAN", "def a := 1\n")
    with contextlib.redirect_stdout(out):
        lakefile = ls.main(["lean_scan.py", tmp])
    check("it reads the .lean extension in any case, and fails on a lakefile.lean in any case",
          ("lean/sub/LakeFile.LEAN" in ls.lean_files(tmp), lakefile,
           "FAIL: lean/sub/LakeFile.LEAN:1: rule 1, a lakefile.lean" in out.getvalue()),
          (True, 1, True))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("test_lean_scan.py: " + ("FAILED" if failed else "passed"))
sys.exit(1 if failed else 0)
