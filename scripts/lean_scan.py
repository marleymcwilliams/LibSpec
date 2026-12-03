"""The token scan of LibSpec's Lean, which scripts/check.sh runs before the build.

usage: python3 scripts/lean_scan.py [ROOT]

It reads every file under ROOT/lean/ whose name ends in .lean, in any case, that git lists,
tracked, or untracked and not ignored. Windows and macOS find a file whatever its case, so the
scan reads names that way too. It leaves out only lean/AxiomAudit.lean and
lean/ComparatorTargets.lean: Lake builds neither, both are metaprograms by design, and code
owners review both. It reads each file as text, comments and strings included, since a scan
that guessed where Lean's comments and strings end could be led past code. It prints the file
and line of each forbidden form, and exits 1 if it finds one.

What it fails on:
1. Code that runs while Lean elaborates, or when a module is imported: the commands, terms and
   tactics in RUNS_CODE, every command named register_*, declare_* or builtin_*, any name with
   simproc in it, any aesop tactic, whose inline rules can run a definition, any `#` command,
   and Linarith's config, oracle, preprocessors and discharger options, which it compiles and
   runs. Lake's too: an import of Lake, of a module under it, or of LakeMain, in any case and
   after any of import's modifiers; its words in RUNS_CODE, and `meta if` with anything Lean
   skips between the two, since other imports bring Lake, Mathlib's Cache library among them;
   and a file named lakefile.lean anywhere under lean/, in any case, since Lake runs a
   configuration written in Lean, and reads lean/lakefile.lean in place of lean/lakefile.toml,
   which the statements check pins.
2. Ways around the kernel or the compiler: `partial`, `+native` and `native :=` anywhere, the
   names in KERNEL, Lake's macros in LAKE_DECLARES, which declare an axiom or unsafe code under
   other names, and `sorryAx` anywhere but the exact string literal "sorryAx". The rules
   before this scan stay: sorry, admit, native_decide, implemented_by, extern, unsafe in any
   case and as part of any name, and an axiom, after any attributes and modifiers.
3. Attributes and options: every attribute but @[ext], written @[...] or with the attribute
   command, and every set_option.
4. Characters that can hide what a line says: Unicode's control, format, surrogate,
   private-use, unassigned, and line and paragraph separator characters (Cc, Cf, Cs, Co, Cn, Zl
   and Zp), the line feed aside, and Cyrillic letters. It reads these in every file, strings
   and comments included, since one in a string can reorder the rest of its line.
5. lean/Gate.lean declaring anything but `def main`. Gate.lean is in no audit, so it must read
   as plain Lean (lex_plain), which lets the scan know its comments and strings exactly.

Its exceptions, each narrower than the rule it leaves alone:
- lean/JSG/Statements.lean may use sorry: its sorrys are the frozen statements' placeholders,
  which Comparator and the statements check cover.
- In lean/JSG/Pilot/Catalogue.lean and Sample.lean, rules 1 to 3 leave out what's inside
  string literals, since the release's titles hold words they forbid. pilot/to_lean.py writes
  both files, and check.sh checks that it did. The scan reads them as Lean does (lex_plain),
  and fails on anything that could move where a string starts or ends. If it finds one, it
  reads that file's strings too.
- The exact string literal "sorryAx", which lean/JSG/Pilot/Calibration.lean uses as data. The
  scan reads text, so it can't tell that literal from a quote that ends one string and starts
  another; any declaration that uses sorryAx fails the axiom audit (lean/AxiomAudit.lean).
"""
import os
import re
import subprocess
import sys
import unicodedata

LEFT_OUT = ("lean/AxiomAudit.lean", "lean/ComparatorTargets.lean")
GENERATED = ("lean/JSG/Pilot/Catalogue.lean", "lean/JSG/Pilot/Sample.lean")
STATEMENTS = "lean/JSG/Statements.lean"
GATE = "lean/Gate.lean"

# Identifier characters, for the word boundaries: ASCII only, so a boundary here is at least as
# loose as grep's, and a rule matches wherever grep's \b version did.
ID = "A-Za-z0-9_"


def word(w):
    """w, with no identifier character before it, nor after it unless w ends in a symbol, as
    eval% does: Lean reads eval%1 as eval% 1."""
    after = "(?![%s])" % ID if re.match("[%s]" % ID, w[-1]) else ""
    return r"(?<![%s])%s%s" % (ID, re.escape(w), after)


def starts(w):
    """Any name that starts with w."""
    return r"(?<![%s])%s" % (ID, re.escape(w))


# Rule 1. Each was found in Lean v4.34.1's source or the pinned packages', as a command, term or
# tactic that evaluates code written in the file, adds code that runs on import, or defines
# syntax whose code runs where it's used.
RUNS_CODE = [
    # Lean's
    "run_cmd", "run_elab", "run_meta", "run_tac", "by_elab", "initialize", "elab",
    "elab_rules", "macro", "macro_rules", "syntax", "notation", "infix", "infixl", "infixr",
    "prefix", "postfix", "binder_predicate", "include_str", "idbg", "test_extern",
    "show_panel_widgets", "bv_decide", "bv_check",
    # Mathlib's
    "notation3", "eval%", "success_if_fail_with_msg", "pi_lower_bound", "pi_upper_bound",
    "lrat_proof", "from_lrat", "polyrith",
    # Mathlib's dependencies': Qq's and ProofWidgets'
    "by_elabq", "run_tacq", "with_panel_widgets", "mk_rpc_widget%",
    # Lake's: run_io runs an IO action, and eval_ver% evaluates a term, as v!"..." and require's
    # version do through it. meta if, which evaluates its condition, has a rule of its own.
    "run_io", "eval_ver%", "v!", "require",
]

# Rule 2's names, each forbidden as part of any name.
KERNEL = ["ofReduceBool", "ofReduceNat", "reduceBool", "reduceNat", "trustCompiler",
          "skipKernelTC", "mkSorry", "setImplementedBy", "addDecl", "addAndCompile", "setEnv",
          "modifyEnv"]

# Lake's macros that declare what rule 2 forbids, under other names: hydrate_opaque_type an
# unsafe def and an @[implemented_by] opaque, family_def an axiom, and the rest a family_def.
LAKE_DECLARES = ["hydrate_opaque_type", "family_def", "data_type", "facet_data", "package_data",
                 "module_data", "library_data", "custom_data"]

SORRYAX_LITERAL = re.compile(r'(?<![%s"\\!#\'])"sorryAx"(?!")' % ID)


def blank_spans(text, spans):
    """text with each span's characters but line feeds turned to spaces, so offsets stay."""
    out, last = [], 0
    for start, end in spans:
        out.append(text[last:start])
        out.append(re.sub(r"[^\n]", " ", text[start:end]))
        last = end
    out.append(text[last:])
    return "".join(out)


def skip_trivia(text, i):
    """The offset of the first character at or after i that Lean doesn't skip between tokens:
    spaces and line feeds, line comments, and block comments, which nest."""
    n = len(text)
    while i < n:
        if text[i].isspace():
            i += 1
        elif text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/-", i):
            depth, i = 1, i + 2
            while i < n and depth:
                if text.startswith("-/", i):
                    depth, i = depth - 1, i + 2
                elif text.startswith("/-", i):
                    depth, i = depth + 1, i + 2
                else:
                    i += 1
        else:
            break
    return i


IMPORT, ALL, META, IF = (re.compile(word(w)) for w in ("import", "all", "meta", "if"))
LAKE_MODULE = re.compile(r"\u00ab(?:lake|lakemain)\u00bb|(?:lake|lakemain)(?![%s'!?])" % ID, re.I)


def lake_imports(text):
    """The offset of each import of Lake, of a module under it, or of LakeMain."""
    for m in IMPORT.finditer(text):
        i = skip_trivia(text, m.end())
        a = ALL.match(text, i)
        if a:
            i = skip_trivia(text, a.end())
        if LAKE_MODULE.match(text, i):
            yield m.start()


def meta_ifs(text):
    """The offset of each meta if."""
    for m in META.finditer(text):
        if IF.match(text, skip_trivia(text, m.end())):
            yield m.start()


def without_sorryax_literal(text):
    return blank_spans(text, [m.span() for m in SORRYAX_LITERAL.finditer(text)])


def everywhere(path):
    return True


def not_statements(path):
    return path != STATEMENTS


# (rule, what it is, a function giving the offset of each match, the files it applies to, how
# the text is prepared for it)
RULES = []


def offsets(regex):
    """A function giving the offset of each of regex's matches in a text."""
    return lambda text: (m.start() for m in regex.finditer(text))


def rule(n, what, pattern, applies=everywhere, prepare=None, flags=0):
    """pattern is a regular expression, or a function giving the offset of each match."""
    find = pattern if callable(pattern) else offsets(re.compile(pattern, flags))
    RULES.append((n, what, find, applies, prepare))


for w in RUNS_CODE:
    rule(1, w + ", which runs code while Lean elaborates", word(w))
rule(1, "an import of Lake, which brings its syntax", lake_imports)
rule(1, "meta if, Lake's, which runs code while Lean elaborates", meta_ifs)
rule(1, "a register_, declare_ or builtin_ command, which adds code that runs on import",
     r"(?<![%s])(?:register|declare|builtin)_[%s]*" % (ID, ID))
rule(1, "a simproc, which runs code while Lean simplifies", "simproc")
rule(1, "aesop, whose inline rules can run a definition while Lean elaborates", starts("aesop"))
rule(1, "a # command", r"#[A-Za-z_]")
rule(1, "a config, oracle, preprocessors or discharger option, which Linarith compiles and runs",
     r"(?<![%s])(?:config|oracle|preprocessors|discharger)\s*:=" % ID)
rule(2, "partial", word("partial"))
rule(2, "+native, native evaluation", r"\+native")
rule(2, "native :=, native evaluation", r"(?<![%s])native\s*:=" % ID)
for w in KERNEL:
    rule(2, w + ", a way around the kernel or the compiler", re.escape(w))
for w in LAKE_DECLARES:
    rule(2, w + ", Lake's, which declares an axiom or unsafe code", word(w))
rule(2, "sorryAx, other than the string literal \"sorryAx\"", "sorryAx",
     prepare=without_sorryax_literal)
rule(2, "sorry", word("sorry"), applies=not_statements)
rule(2, "admit", word("admit"))
rule(2, "native_decide, native evaluation", "native_decide")
rule(2, "implemented_by", word("implemented_by"))
rule(2, "extern", word("extern"))
rule(2, "unsafe", "unsafe", flags=re.I)
rule(2, "an axiom", r"^[^\S\n]*(?:@\[[^\]\n]*\][^\S\n]*)*"
     r"(?:(?:private|protected|noncomputable|partial)[^\S\n]+)*axiom\s", flags=re.M)
rule(3, "an attribute other than @[ext]", r"@\[(?!ext\])")
rule(3, "the attribute command", r"(?<![%s])attribute\s*\[" % ID)
rule(3, "set_option", word("set_option"))

# Rule 4.
HIDDEN = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}


def hides(ch):
    """Whether ch can hide what a line says: rule 4."""
    if ch == "\n":
        return False
    return unicodedata.category(ch) in HIDDEN or "CYRILLIC" in unicodedata.name(ch, "")


def visible(s):
    """s, with each character rule 4 forbids shown as <U+XXXX>, so a report can't hide one."""
    return "".join("<U+%04X>" % ord(ch) if hides(ch) else ch for ch in s)


# Rule 5. The commands that declare something, besides the ones rule 1 forbids everywhere.
DECLARES = ["def", "theorem", "lemma", "abbrev", "instance", "example", "opaque", "axiom",
            "inductive", "structure", "class", "mutual", "deriving", "alias", "irreducible_def"]

# The tokens pilot/to_lean.py writes before a string. After any of them, Lean reads a string as
# a plain string literal; after a name, such as throwError, it may read an interpolated one,
# whose braces hold code and other strings.
STRING_AFTER = ("++", ":=", ",", "[", "(")


def lex_plain(text):
    """Reads text as Lean does, if it holds only code, line and nested block comments, and
    plain strings. Returns the text with each string's contents blanked, the same with each
    comment blanked too, and [(offset, what)] for anything that could move where a string or a
    comment starts or ends: a character literal or prime, a name in guillemets, a string after
    anything but STRING_AFTER or `some`, an escape other than \\\\ and \\", a string that runs past
    its line or never ends, a comment that never ends, and a comment mark right after a
    symbol, which Lean might read as part of a longer token."""
    n = len(text)
    strings, comments, problems = [], [], []
    i = 0
    while i < n:
        c = text[i]
        if text.startswith("--", i) or text.startswith("/-", i):
            if i > 0 and text[i - 1] not in " \t\n":
                problems.append((i, "a comment mark right after %r" % text[i - 1]))
            start = i
            if c == "-":
                j = text.find("\n", i)
                i = n if j < 0 else j
            else:
                # "/--" and "/-!" open doc comments, whose third character can't close them.
                i += 3 if text[i + 2:i + 3] in ("-", "!") else 2
                depth = 1
                while i < n and depth:
                    if text.startswith("-/", i):
                        depth -= 1
                        i += 2
                    elif text.startswith("/-", i):
                        depth += 1
                        i += 2
                    else:
                        i += 1
                if depth:
                    problems.append((start, "a comment that never ends"))
            comments.append((start, i))
        elif c == '"':
            j = i - 1
            while j >= 0 and text[j] in " \t\n":
                j -= 1
            after_some = (text.endswith("some", 0, j + 1)
                          and (j < 4 or not re.match(r"[%s'!?.]" % ID, text[j - 4])))
            if not (any(text.endswith(t, 0, j + 1) for t in STRING_AFTER) or after_some):
                problems.append((i, "a string after %r, which Lean might read as a raw or "
                                    "interpolated one" % text[max(0, j - 11):j + 1]))
            k = i + 1
            while k < n and text[k] != '"':
                if text[k] == "\\":
                    if text[k + 1:k + 2] not in ("\\", '"'):
                        problems.append((k, "an escape other than \\\\ and \\\""))
                    k += 2
                    continue
                if text[k] == "\n":
                    problems.append((k, "a string that runs past its line"))
                k += 1
            if k >= n:
                problems.append((i, "a string that never ends"))
            strings.append((i + 1, min(k, n)))
            i = k + 1
        elif c == "'":
            problems.append((i, "a character literal, or a prime, which the scan can't tell "
                                "from one here"))
            i += 1
        elif c in "\u00ab\u00bb":
            problems.append((i, "a name in guillemets, which can hold a quote"))
            i += 1
        else:
            i += 1
    no_strings = blank_spans(text, strings)
    spans = sorted(strings + comments)
    return no_strings, blank_spans(text, spans), problems


def gate_problems(text):
    """Rule 5: [(offset, what)] for what lean/Gate.lean declares besides `def main`, or for
    anything that keeps it from reading as plain Lean."""
    _, code, problems = lex_plain(text)
    out = [(o, "Gate.lean must read as plain Lean, so the scan can see its commands: " + w)
           for o, w in problems]
    found = [(m.start(), m.group(0)) for d in DECLARES for m in re.finditer(word(d), code)]
    mains = [o for o, d in found if d == "def" and re.match(r"def\s+main(?![%s'!?.])" % ID, code[o:])]
    for o, d in sorted(found):
        if not (d == "def" and o == (mains[0] if mains else None)):
            out.append((o, "Gate.lean declares something besides def main: " + d))
    if not mains:
        out.append((0, "Gate.lean doesn't declare def main"))
    return out


def scan(path, text):
    """Every forbidden form in one file: [(line, rule, what, excerpt)], in order."""
    lines = text.split("\n")
    found = []

    def add(offset, n, what):
        line = text.count("\n", 0, offset) + 1
        found.append((line, n, what, visible(lines[line - 1].strip())[:110]))

    for ch in sorted(set(text)):
        if hides(ch):
            name = unicodedata.name(ch, unicodedata.category(ch))
            for m in re.finditer(re.escape(ch), text):
                add(m.start(), 4, "U+%04X, %s" % (ord(ch), name))
    words = text
    if path in GENERATED:
        no_strings, _, problems = lex_plain(text)
        for o, what in problems:
            add(o, 1, "in a generated file, " + what)
        if not problems:
            words = no_strings
    for n, what, find, applies, prepare in RULES:
        if applies(path):
            for o in find(prepare(words) if prepare else words):
                add(o, n, what)
    if path.rsplit("/", 1)[-1].lower() == "lakefile.lean":
        add(0, 1, "a lakefile.lean, which Lake runs, and reads in place of lakefile.toml")
    if path == GATE:
        for o, what in gate_problems(text):
            add(o, 5, what)
    return sorted(found)


def lean_files(root):
    """lean/'s .lean files, the extension in any case, as git lists them, tracked, or untracked
    and not ignored, less LEFT_OUT. Each is a path relative to root, with forward slashes."""
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard", "--", "lean"], capture_output=True, check=True)
    paths = sorted({p for p in out.stdout.decode("utf-8").split("\0")
                    if p.lower().endswith(".lean")})
    return [p for p in paths
            if p not in LEFT_OUT and os.path.isfile(os.path.join(root, *p.split("/")))]


def main(argv):
    if len(argv) > 2:
        print("usage: python3 scripts/lean_scan.py [ROOT]", file=sys.stderr)
        return 2
    root = argv[1] if len(argv) == 2 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = lean_files(root)
    if not files:
        print("FAIL: git listed no .lean file under lean/")
        return 1
    failed = 0
    for p in files:
        with open(os.path.join(root, *p.split("/")), "rb") as f:
            data = f.read()
        try:
            found = scan(p, data.decode("utf-8"))
        except UnicodeDecodeError as e:
            found = [(0, 4, "not UTF-8: %s" % e, "")]
        for line, n, what, excerpt in found[:20]:
            print("FAIL: %s:%d: rule %d, %s: %s" % (p, line, n, what, excerpt))
        if len(found) > 20:
            print("FAIL: %s: and %d more" % (p, len(found) - 20))
        failed += bool(found)
    if failed:
        print("lean_scan.py: forbidden forms in %d of %d files" % (failed, len(files)))
        return 1
    print("ok: %d files under lean/, none with a forbidden form" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
