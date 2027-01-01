"""Tests of pilot/structure.py's rules, which scripts/check.sh runs: which names a declaration uses
and which it binds itself, each name looked up as Lean would among what stands before it, and the
levels, main steps and reading worked out from that. They use synthetic Lean text in a temporary
folder, and need no network and no release. Run them with `python3 -B`, so that importing the
script leaves no bytecode.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

pilot = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pilot")
sys.path.insert(0, pilot)
import structure as st  # noqa: E402

# On Windows, a pipe's default encoding can't print every label here.
sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
failed = False


def check(label, got, want):
    global failed
    if got == want:
        print(f"ok: {label}")
    else:
        print(f"FAIL: {label}: expected {want!r}, got {got!r}")
        failed = True


def write(root, files):
    for rel, text in files.items():
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def used(text):
    """The names a declaration's text uses, without the ones it binds and the words in between."""
    tokens = st.TOKEN.findall(text)
    places, _, bound = st.words(tokens, st.HEAD)
    return " ".join(n for n in dict.fromkeys(tokens[i] for i in places)
                    if n.split(".")[0] not in bound and n not in "by exact in with using".split())


# What a declaration binds itself isn't a name that it uses.
check("a signature's names are bound, and their types are used",
      used(" {x : A} [inst : B x] (h k : C x) : D x h k := e"), "A B C D e")
check("a number with its type isn't a binder", used(" : (big : ℝ) < 1 := e"), "big ℝ e")
check("∀, ∃, fun, ∑ and ∫ bind up to their comma or arrow",
      used(" : ∀ x ∈ a, ∃ y > b, ∑ i : I, f i = ∫ t in c, g t := fun x ⟨u, v⟩ ↦ k x u v"),
      "a b I f c g k")
check("a sum's `with` binds nothing", used(" : ∑ x ∈ s with p x, f x = 0 := e"), "s p f e")
check("a set's variable is bound", used(" := {x | p x} ∪ {y ∈ s | q y} ∪ {z : A | r z}"),
      "p s q A r")
check("tactics bind to the end of the line, not past it",
      used(" : a := by\n  intro x hx\n  obtain ⟨y, hy⟩ | hz := b x\n  ext\n  exact c hx hy hz"),
      "a b c")
check("`if` and `by_cases` bind a name only before a colon",
      used(" := if h : p then a h else if q then b else by by_cases k : r\n  exact c k"),
      "if p then a else q b r c")
check("the names in a pattern are bound",
      used(" : ℕ → ℕ\n  | 0 => a\n  | n + 1 => b n\n  | .node l r => c l r"), "ℕ a b c")
check("a type after a binder doesn't swallow its arrow",
      used(" := |a| + (fun x : A => b x) c"), "a A b c")

# Lookup, in a release in miniature. In S.lean, every name below means one thing to Lean, and
# something else to a reader that overlooks where it stands.
LOOKUP = {
    "OAI/Base.lean": """import Mathlib
namespace OAI
/-- Comments name things: main. -/
theorem shared : True := trivial
private theorem hidden : True := trivial
namespace Tools
theorem helper : True := trivial
protected theorem shielded : True := trivial
theorem left_out : True := trivial
structure Box where
  size : ℕ
  lid_is_closed : Prop
inductive Kind | red | blue
theorem Box.only_here (b : Box) : True := trivial
end Tools
theorem shielded : True := trivial
theorem left_out : True := trivial
namespace Deep.Down
theorem found : True := trivial
end Deep.Down
end OAI
""",
    "OAI/Far.lean": "theorem OAI.Inner.shared : True := trivial\n"
                    "theorem OAI.far : True := trivial\n",
    "OAI/S.lean": """import OAI.Base
namespace OAI.Inner
open Tools

theorem by_namespace : True := shared
theorem shared : True := shared
theorem now_inner : True := shared
theorem from_root : True := _root_.OAI.shared
theorem unseen : True := far
theorem other_files_private : True := hidden
theorem opened : True := helper
theorem protected_name : True := shielded
theorem protected_in_full : True := Tools.shielded
theorem a_string : "helper" = "helper" := rfl
theorem bound (helper : True) : True := helper
theorem by_type (b : Box) : True := b.only_here
theorem by_last (b : ℕ → Box) : True := (b 0).only_here
theorem a_field (b : ℕ → Box) : Prop := (b 0).lid_is_closed
theorem a_constructor : Kind := .red
theorem a_constructor_in_full : True := Kind.red.elim
private theorem mine : True := trivial
@[simp]
theorem uses_mine :
    True :=
  mine

section
variable {n : ℕ} (b : Box) [NeZero n]
local notation "K" => Kind
local notation "⟪" x "⟫" => helper x
theorem by_variable : b = b := rfl
theorem no_variable : True := trivial
theorem by_notation (k : K) : True := trivial
theorem by_signs : True := ⟪trivial⟫
include b
theorem by_include : True := trivial
end

theorem after_section (k : K) : b = b := rfl
end OAI.Inner

namespace OAI
open Tools hiding left_out
open Deep
theorem hides : True := left_out
theorem by_half_a_namespace : True := Down.found
theorem Tools.dotted : True := helper
end OAI
open OAI.Tools (shielded Kind) in
theorem one_command : Kind.red = Kind.red := shielded
theorem outside : True := helper
theorem one_proof : True := by
  open OAI.Tools in
  have h := helper
  exact h
theorem but_not_the_next : True := helper
  open OAI.Tools in
  theorem one_indented_command : True := helper
open OAI.Tools renaming helper → aide
theorem renamed : True := aide
theorem but_not_the_old_name : True := helper
""",
}
USES = {
    "OAI.Inner.by_namespace": ["OAI.shared"],
    "OAI.Inner.shared": [],  # itself, which is a loop, and no other one
    "OAI.Inner.now_inner": ["OAI.Inner.shared"],
    "OAI.Inner.from_root": ["OAI.shared"],
    "OAI.Inner.unseen": [], "OAI.Inner.other_files_private": [],
    "OAI.Inner.opened": ["OAI.Tools.helper"],
    "OAI.Inner.protected_name": ["OAI.shielded"],
    "OAI.Inner.protected_in_full": ["OAI.Tools.shielded"],
    "OAI.Inner.a_string": [], "OAI.Inner.bound": [],
    "OAI.Inner.by_type": ["OAI.Tools.Box", "OAI.Tools.Box.only_here"],
    "OAI.Inner.by_last": ["OAI.Tools.Box", "OAI.Tools.Box.only_here"],
    "OAI.Inner.a_field": ["OAI.Tools.Box"],
    "OAI.Inner.a_constructor": ["OAI.Tools.Kind"],
    "OAI.Inner.a_constructor_in_full": ["OAI.Tools.Kind"],
    "OAI.Inner.uses_mine": ["OAI.Inner.mine"],
    "OAI.Inner.by_variable": ["OAI.Tools.Box"], "OAI.Inner.no_variable": [],
    "OAI.Inner.by_notation": ["OAI.Tools.Kind"], "OAI.Inner.by_signs": ["OAI.Tools.helper"],
    "OAI.Inner.by_include": ["OAI.Tools.Box"], "OAI.Inner.after_section": [],
    "OAI.hides": ["OAI.left_out"], "OAI.by_half_a_namespace": ["OAI.Deep.Down.found"],
    "OAI.Tools.dotted": ["OAI.Tools.helper"],
    "one_command": ["OAI.Tools.Kind", "OAI.Tools.shielded"],
    "outside": [], "one_proof": ["OAI.Tools.helper"], "but_not_the_next": [],
    "one_indented_command": ["OAI.Tools.helper"],
    "renamed": ["OAI.Tools.helper"], "but_not_the_old_name": [],
}

# After a dot, what counts is the type of what stands before it. In Types.lean, two types have a
# `big`, so only the type can tell which one is meant. Where the text doesn't give the type, the
# name can: a long one that no other declaration has, or the only one whose type is at hand.
TYPES = {
    "OAI/Types.lean": """import Mathlib
theorem OAI.reads_it (h : Nat) : True := h.mathlibs_as_well
namespace OAI.Types
structure One where
  size : ℕ
theorem One.big (x : One) : True := trivial
structure Two where
  one : One
  same : one.size = one.big.size
theorem Two.big (x : Two) : True := trivial
structure Wide (S : Type u) extends One, Two where
def Same := One
structure Space where
  n : ℕ
def Space.Point (S : Space) := Fin S.n
theorem Space.Point.big (x : One) : True := trivial
def make (n : ℕ) : One := ⟨n⟩
theorem there_is (n : ℕ) : ∃ x : One, True := trivial
def Hidden := ∃ x : Two, True
theorem One.long_enough (x : One) : True := trivial
theorem Two.long_enough (x : Two) : True := trivial
theorem far_away.long_enough : True := trivial
theorem One.only_one (x : One) : True := trivial
theorem One.mathlibs_too (x : One) : True := trivial
theorem One.mathlibs_as_well (x : One) : True := trivial
theorem One.tiny (x : One) : True := trivial
theorem gives (S : Space) : ∃ x : S.Point, True := trivial
private theorem One.out_of_sight (x : One) : True := trivial
theorem omega : True := trivial
end OAI.Types
""",
    # It sees nothing of the release's, so the name that it writes after a dot is Mathlib's, like
    # the one in the first line of Types.lean.
    "OAI/Mathlibs.lean": "import Mathlib\ntheorem OAI.writes (h : Nat) : True := h.mathlibs_too\n",
    "OAI/T.lean": """import OAI.Types
import OAI.Mathlibs
open OAI _root_.OAI.Types

theorem binder (x : Two) : True := x.big
theorem quantifier : ∀ x : Two, True := by
  intro x
  exact x.big
theorem value : True := by
  have h := make 1
  exact h.big
theorem no_name : True := by
  have := make 1
  exact this.big
theorem brackets : True := (make 1).big
theorem constructor_of_one : True := (One.mk 1).big
theorem field (x : Two) : True := x.one.big
theorem field_by_number (x : Two) : True := by
  have h := x.1
  exact h.big
theorem above_it (x : Wide ∅) : True := x.big
theorem defined_as (x : Same) : True := x.big
theorem of_a_space (S : Space) (x : S.Point) : True := x.big
theorem of_mathlibs_type (x : Nat) : True := x.big
theorem of_mathlibs_type_too (x : Nat) : True := x.only_one
theorem in_an_instance [Nonempty (Wide One)] : True := trivial

theorem one_has_it (x : ℕ → One) : True := by
  obtain ⟨y⟩ := x
  exact y.only_one
theorem mathlib_has_it (x : ℕ → One) : True := by
  obtain ⟨y⟩ := x
  exact y.mathlibs_too
theorem mathlib_has_it_as_well (x : ℕ → One) : True := by
  obtain ⟨y⟩ := x
  exact y.mathlibs_as_well
theorem nobody_sees_it (x : ℕ → One) : True := by
  obtain ⟨y⟩ := x
  exact y.out_of_sight
theorem at_hand : True := by
  obtain ⟨y⟩ := there_is 1
  exact y.long_enough
theorem at_hand_in_a_definition (h : Hidden) : True := by
  obtain ⟨y⟩ := h
  exact y.long_enough
theorem either (h : One ∧ Two) : True := by
  obtain ⟨_, y⟩ := h
  exact y.long_enough
theorem a_short_name_at_hand : True := by
  obtain ⟨y⟩ := there_is 1
  exact y.big
theorem a_field_at_hand : True := by
  obtain ⟨y⟩ := there_is 1
  exact y.size
theorem at_hand_after_a_dot (S : Space) : True := by
  obtain ⟨y⟩ := gives S
  exact y.big
theorem a_short_name_alone (x : ℕ → Nat) : True := by
  obtain ⟨y⟩ := x
  exact y.tiny

theorem a_tactic : True := by omega
theorem a_tactic_on_its_line (x : One) : True := by
  have h := x.big
  omega
theorem not_a_tactic : True := id omega
theorem a_function : id = id := funext (make 1).big
""",
}
TYPED = {
    "binder": ["Two", "Two.big"], "quantifier": ["Two", "Two.big"],
    "value": ["One.big", "make"], "no_name": ["One.big", "make"],
    "brackets": ["One.big", "make"], "constructor_of_one": ["One", "One.big"],
    "field": ["One.big", "Two"], "field_by_number": ["Two"],
    "above_it": ["One.big", "Wide"], "defined_as": ["One.big", "Same"],
    "of_a_space": ["Space", "Space.Point", "Space.Point.big"],
    "of_mathlibs_type": [], "of_mathlibs_type_too": [], "in_an_instance": ["One", "Wide"],
    "one_has_it": ["One", "One.only_one"], "mathlib_has_it": ["One"],
    "mathlib_has_it_as_well": ["One"], "nobody_sees_it": ["One"],
    "at_hand": ["One.long_enough", "there_is"],
    "at_hand_in_a_definition": ["Hidden", "Two.long_enough"], "either": ["One", "Two"],
    "a_short_name_at_hand": ["One.big", "there_is"], "a_field_at_hand": ["One", "there_is"],
    "at_hand_after_a_dot": ["Space", "Space.Point.big", "gives"], "a_short_name_alone": [],
    "a_tactic": [], "a_tactic_on_its_line": ["One", "One.big"], "not_a_tactic": ["omega"],
    "a_function": ["One.big", "make"],
    "OAI.Types.Two": ["OAI.Types.One", "OAI.Types.One.big"],
}

# A proof in miniature. main rests on left and right, and everything ends in base, which rests on
# Size. left needs a1, which needs three more, and b1, which needs two. right hands everything it
# needs on to core, which needs ten. main names Size too, but the longest way up to it is the one
# that counts. Nothing uses spare.
def leaves(names):
    return "".join(f"theorem {n} : Size = Size := base\n" for n in names.split())


PROOF = {
    "OAI/Defs.lean": "namespace OAI\ndef Size := 1\ntheorem base : Size = 1 := rfl\n"
                     "theorem spare : True := trivial\nend OAI\n",
    "OAI/Main.lean": "import OAI.Defs\nnamespace OAI\n" + leaves("a2 a3 a4 b2 b3") +
                     "theorem a1 : Size = 1 := by simp [a2, a3, a4]\n"
                     "theorem b1 : Size = 1 := b2.trans b3\n"
                     "theorem left : Size = 1 := a1.trans b1\n" +
                     leaves("r0 r1 r2 r3 r4 r5 r6 r7 r8 r9") +
                     "theorem core : Size = 1 := by simp [r0, r1, r2, r3, r4, r5, r6, r7, r8, r9]\n"
                     "theorem right : Size = 1 := core\n"
                     "instance : Inhabited Nat := ⟨1⟩\n"
                     "theorem main : Size = 1 := by\n  have := left\n  exact right\nend OAI\n",
    "ComparatorChallenges/Small.lean": "import Mathlib\nnamespace OAI\ndef Size := 1\n"
                                       "instance : Inhabited Nat := ⟨1⟩\n"
                                       "theorem main : Size = 1 := sorry\nend OAI\n",
    # Its statement is made with what it imports: Wide, which rests on Size. It doesn't use Other.
    "OAI/Wide.lean": "import OAI.Defs\nnamespace OAI\ndef Wide := Size\ndef Other := Size\n"
                     "theorem about : Wide = 1 := rfl\nend OAI\n",
    "OAI/Two.lean": "import OAI.Wide\ntheorem OAI.two : OAI.Wide = 1 := OAI.about\n",
    "ComparatorChallenges/Two.lean": "import OAI.Wide\ntheorem OAI.two : OAI.Wide = 1 := sorry\n",
    # Two theorems, the second about a definition that stands after the first.
    "OAI/Pair.lean": "import OAI.Defs\nnamespace OAI\ntheorem first : Size = 1 := base\n"
                     "def Later := Size\ntheorem second : Later = 1 := first\nend OAI\n",
    "ComparatorChallenges/Pair.lean": "import Mathlib\nnamespace OAI\ndef Size := 1\n"
                                      "theorem first : Size = 1 := sorry\ndef Later := Size\n"
                                      "theorem second : Later = 1 := sorry\nend OAI\n",
}
CATALOGUE = {"source": {"commit": st.COMMIT},
             "challenges": [{"name": "Small", "solutionModule": "OAI.Main",
                             "theorems": ["OAI.main"]},
                            {"name": "Two", "solutionModule": "OAI.Two", "theorems": ["OAI.two"]},
                            {"name": "Pair", "solutionModule": "OAI.Pair",
                             "theorems": ["OAI.first", "OAI.second"]}]}

tmp = tempfile.mkdtemp()
try:
    lean = os.path.join(tmp, "lookup")
    write(lean, LOOKUP)
    proof = st.Proof(lean, "OAI.S")
    names = {d.name: d for d in proof.decls}
    check("a file is read after the ones it imports", list(proof.sees), ["OAI.Base", "OAI.S"])
    for name, want in USES.items():
        got = sorted(proof.decls[u].name for u in proof.uses(names[name]))
        check(f"{name.split('.')[-1].replace('_', ' ')}: what it uses", got, want)
    d = names["OAI.Inner.uses_mine"]
    lines = LOOKUP["OAI/S.lean"].split("\n")
    check("a declaration's lines start at its attributes, and go on to the next one",
          (lines[d.line - 1], lines[d.end - 1]), ("@[simp]", ""))

    lean = os.path.join(tmp, "types")
    write(lean, TYPES)
    proof = st.Proof(lean, "OAI.T")
    names = {d.name: d for d in proof.decls}
    for name, want in TYPED.items():
        got = sorted(proof.decls[u].name for u in proof.uses(names[name]))
        want = [n if "." in name else f"OAI.Types.{n}" for n in want]
        check(f"by type, {name.replace('_', ' ')}", got, want)

    lean = os.path.join(tmp, "proof")
    write(lean, PROOF)
    small, two, pair = (st.outline(lean, c) for c in CATALOGUE["challenges"])
    check("each level counts the longest ways down", small["levels"], [1, 3, 3, 15, 1, 1])
    check("the theorem is counted apart, and what the proof doesn't use isn't",
          (small["lemmas"], small["definitions"]), (21, 2))
    check("the theorem's place is its file and lines", small["theorems"],
          [{"module": "OAI.Main", "line": 24, "end": 26}])
    check("the main steps, the largest part first: core for right, which hands it all on, and a1, "
          "but not b1, whose part is too small",
          [s["name"] for s in small["steps"]], ["OAI.core", "OAI.left", "OAI.a1"])
    check("a step gathers what only it needs: base and Size aren't one step's alone",
          [s["gathers"] for s in small["steps"]], [11, 8, 4])
    check("a step under another one counts in its part, and is left out of its own",
          [(s["under"], s["level"], s["own"]) for s in small["steps"]],
          [(None, 2, [2, 1, 10]), (None, 1, [1, 1, 1, 2]), (1, 2, [2, 1, 3])])
    check("what rests on a step, the theorem among it", [s["falls"] for s in small["steps"]],
          [2, 1, 2])
    check("a person reads Size, at its level, and the unnamed instance, a step up",
          small["reading"], [1, 1, 0, 0, 0, 1])
    check("where the statement's file imports the release's, a person reads what it uses there",
          (two["levels"], two["reading"]), ([1, 1, 1, 1], [2, 1, 1]))
    check("a theorem that another one uses stands a step up, and a definition may come after it",
          (pair["levels"], pair["lemmas"], pair["reading"]), ([1, 2, 1, 1], 1, [1, 1, 0, 1]))

    data, out = os.path.join(tmp, "catalogue.json"), os.path.join(tmp, "structure.json")
    with open(data, "w", encoding="utf-8") as f:
        json.dump(CATALOGUE, f)

    def run(*args):
        return subprocess.run([sys.executable, "-B", os.path.join(pilot, "structure.py"), lean,
                               data, *args], capture_output=True, check=False)

    first = run()
    with open(out, "wb") as f:
        f.write(first.stdout)
    check("the output is the outlines, with the pin they're read at",
          (json.loads(first.stdout)["source"]["commit"], json.loads(first.stdout)["challenges"]),
          (st.COMMIT, [small, two, pair]))
    check("a second run gives the same bytes, two at a time too", run("--jobs", "2").stdout,
          first.stdout)
    check("--check passes on what the script wrote",
          run("--check", out, "Small", "Two").returncode, 0)
    with open(out, "wb") as f:
        f.write(first.stdout.replace(b'"lemmas":21', b'"lemmas":22'))
    changed = run("--check", out, "Small", "Two")
    check("--check fails on a changed number, and says where",
          (changed.returncode, changed.stdout.decode().split()),
          (1, ["FAIL:", "Small", "ok:", "Two"]))
    check("a name that the catalogue doesn't have is refused",
          run("--check", out, "Nope").returncode, 1)
finally:
    shutil.rmtree(tmp)

print("test_structure.py: " + ("FAILED" if failed else "passed"))
sys.exit(1 if failed else 0)
