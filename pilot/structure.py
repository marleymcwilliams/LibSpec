"""An outline of each challenge's proof, for the picture of it that LibSpec's UI draws: how many
lemmas and definitions stand behind its theorems, how many steps up each one is, which few of them
gather most of the proof, and how much is left for a person to read.

usage: python3 pilot/structure.py LEAN_DIR DATA > pilot/data/structure.json
       python3 pilot/structure.py LEAN_DIR DATA --check pilot/data/structure.json NAME...

LEAN_DIR and DATA are as in pilot/imports.py: the release's lean/ directory at the pinned commit,
checked out as files only, and the collector's output (pilot/data/catalogue.json), which names
each challenge's theorems and solution module. The second form outlines the challenges named, and
fails unless the file holds the same for them. With `--jobs N`, either one reads N challenges at a
time.

It reads the release's files as text, and never runs, imports or builds anything from it. For each
challenge, it reads the solution's file and every file of the release that it imports, at any
depth, and looks up the names that each declaration writes as Lean would: in the namespaces around
it, then in the opened ones, among what stands before it in its file or in a file it imports. For
the name after a dot, as in `h.symm`, it works out the type of what stands before the dot, where
the text gives it. Followed from the challenge's theorems, that gives what the proof uses. In the
output:

- `levels` counts the theorems at level 0, and everything else as many steps up as the longest way
  down from it to a theorem has. A theorem that another one uses stands above it.
- `reading` counts, at the same levels, what the theorems' statements leave for a person to read:
  the definitions, types and instances in the file that Comparator takes the statements from, as
  pilot/reading_list.py lists them, and the ones they use in any file of the release it imports.
- `steps` are the main steps, at most seven: the lemmas and definitions that gather the largest
  parts of the proof, where a part is what only that one needs. `gathers` counts the part, with
  the step itself, `falls` counts what rests on the step, `under` gives the step whose part it's
  in, by its place in the list, and `own` counts its part at each level, without the parts of the
  steps under it.
- `reading` and `own` start with their first level, and count from there.

An outline, never a check. Text can't see what Lean finds by itself, such as an instance or a simp
lemma, and a pattern can take a name for another one. Nothing reads the outline but the UI: not
the collector, not lean/JSG/Pilot/, not the gate.
"""
import argparse
import json
import math
import os
import re
import sys
from bisect import bisect_left, bisect_right
from collections import Counter
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from imports import COMMIT, header_imports  # noqa: E402
from reading_list import (DEFINITIONS, NOTATION, REPOSITORY, TYPES, code_only,  # noqa: E402
                          declarations)

# A step gathers at least LEAST, and at least SHARE of the proof. One that hands PASSED_ON of its
# part or more on to a single other one is passed over, for that one.
MOST_STEPS, LEAST, SHARE, PASSED_ON = 7, 4, 0.03, 0.86

LEMMAS = ("theorem", "lemma", "axiom", "alias")
READ = DEFINITIONS + TYPES + ("instance",)
SCOPES = ("namespace", "section", "mutual", "end", "open", "export", "variable", "universe",
          "include")
OTHERS = ("omit", "example", "attribute", "set_option", "import", "macro", "macro_rules", "syntax",
          "elab", "elab_rules", "simproc", "initialize", "run_cmd", "run_meta")

# A name as Lean's lexer reads it (src/Init/Meta/Defs.lean: isIdFirst and isIdRest).
LETTERS = ("AZ", "az", "__", "\u00c0\u00d6", "\u00d8\u00f6", "\u00f8\u017f", "\u0391\u039f",
           "\u03a1\u03a2", "\u03a4\u03a9", "\u03b1\u03ba", "\u03bc\u03fb", "\u1f00\u1ffe",
           "\u2100\u214f", "\U0001d49c\U0001d59f")
LETTER = "".join(f"{a}-{b}" for a, b in LETTERS)
PART = (rf"(?:[{LETTER}][{LETTER}0-9'!?\u2080-\u2089\u2090-\u209c\u1d62-\u1d6a\u2c7c]*"
        r"|«[^»\n]*»)")
NAME = rf"{PART}(?:\.{PART})*"
STARTS = frozenset(chr(c) for a, b in LETTERS for c in range(ord(a), ord(b) + 1)) | {"«"}
TOKEN = re.compile(rf"ℝ≥0∞?|{NAME}|\d+|:=|=>|\n|[λΣΠ]|[^\w\s]")

MODIFIERS = (r"(?:(?:private|protected|noncomputable|partial|unsafe|nonrec|public|meta|scoped"
             r"|local)(?:\[[^\]\n]*\])?\s+)*")
COMMAND = re.compile(
    rf"^([ \t]*)(?:@\[(?:[^\[\]]|\[[^\[\]]*\])*\]\s*)*({MODIFIERS})"
    rf"({'|'.join(LEMMAS + READ + SCOPES + NOTATION + OTHERS)})(?![\w'.!?])", re.M)
DECLARED = re.compile(rf"\s*(?:\(\s*priority\s*:=[^)]*\)\s*)?({NAME})(?:\.\{{[^}}]*\}})?")
CLASS_KIND = re.compile(r"\s+(?:inductive|abbrev)(?=\s)")
CONSTRUCTOR = re.compile(rf"\|\s*({PART})")
FIELD = re.compile(rf"^([ \t]+)[({{]?((?:{PART}[ \t]+)*{PART})[^\n:=]*:(?!=)", re.M)
STRING = re.compile(r"""'\\?"'|"(?:[^"\\]|\\.)*\"""", re.S)
AFTER_DOT = re.compile(rf"\.({PART})")
ONE_MORE = re.compile(r"\bin\s*$")  # `open X in`, for the next command alone
OPEN_IN = re.compile(r"(?<![\w.'])open\s+([^\n]+?)\s+in(?=\s)\s*")  # in a proof, for what follows
BEGINS = re.compile(rf"@\[|{MODIFIERS}(?:{'|'.join(LEMMAS + READ + SCOPES + NOTATION + OTHERS)})\b")

# The words that bind the names after them, up to a symbol that ends the run. After the second
# kind, the line's end does too, and after the third, they bind a name only if a colon follows.
BINDERS = frozenset("∀ ∃ λ Σ Π ∑ ∏ ⨆ ⨅ ⋃ ⋂ ∫ ⨍ ⨁ ⨂ ∐ fun".split())
TACTICS = frozenset("intro intros rintro ext ext1 funext choose choose! obtain with have let set "
                    "haveI letI replace rename_i next case for by_contra by_contra!".split())
NAMING = frozenset(("if", "by_cases", "suffices", "generalize", "wlog"))
STOPS = frozenset("using at from in by then else do where extends generalizing to".split())
NOTHING = frozenset("by match if do calc nomatch have let show from".split())  # as a value's head
# Mathlib's fields that can give something of the release's own types.
ANY = frozenset("choose choose_spec some some_spec some_mem val property prop left right fst snd "
                "out down get get! elim".split())
PLAIN = frozenset(".@!?'⁻∅⊤⊥∞‖|↑↥⇑⌊⌋⌈⌉₊⁅⁆⟪⟫#√")  # symbols that head nothing
THIS = frozenset("have haveI let letI suffices".split())  # they bind `this` if no name follows
# Tactics whose name the release gives to a declaration of its own, too.
ALSO = frozenset("abel apply bound calc cases cc change clear congr constructor continuity "
                 "contradiction conv convert decide delta exact field finiteness first group "
                 "induction injection left lift linear_combination measurability module monoidal "
                 "omega order positivity push refine rename repeat right ring rotate show simp "
                 "specialize split subst swap symm trans trivial unfold use".split())
OPENERS, CLOSERS = frozenset("([{⦃⟨"), frozenset(")]}⦄⟩")
# What the names at a place are: uses in TEXT, and the ones being bound anywhere else, in a
# declaration's HEAD before its colon, in a RUN after a binder, to the LINE's end after a tactic, or
# in a binder's GROUP or PATTERN. In an INSTANCE, `[…]`, they're uses but for a name and a colon.
TEXT, HEAD, RUN, LINE, GROUP, PATTERN, INSTANCE = range(7)
BRACKET = {"(": GROUP, "{": GROUP, "⦃": GROUP, "⟨": PATTERN, "[": INSTANCE}


def words(tokens, mode=TEXT):
    """What a piece of Lean text writes, by place: the names it uses; the fields it takes of what
    isn't a name, as in `(f x).g`, each with the place of that bracket, or None; and for each name
    that it binds itself, each time it does so, where its type begins, or its value, as a number
    below 0, or 0 for neither. A declaration's text after its name is read from mode HEAD."""
    uses, loose, bound = [], [], {}
    # The names of the run so far. Where a pattern `| … =>` may have begun, as a place in uses. How
    # many binders with a type, such as `∀ x : T,`, still wait for their comma or arrow. What a
    # closing bracket goes back to. The bracket closed last, from and to.
    names, bar, typed, stack, closed = [], None, 0, [], (0, 0)
    last = before = -1

    def bind(x):
        bound.setdefault(x, []).append(0)

    for i, t in enumerate(tokens):
        if t == "\n":
            bar, mode = None, TEXT if mode == LINE else mode
            continue
        its = tokens[last] if last >= 0 else ""  # the token before
        if t[0] in STARTS:
            if its == ".":
                of = closed[0] if closed[1] == last - 1 and tokens[closed[0]] == "(" else None
                loose.append((i, of))
            elif t in BINDERS:
                mode, names = RUN, []
            elif t in TACTICS and not (
                    t == "with" and typed  # ∑ x ∈ s with p x, …
                    or t == "funext" and its != "by" and not is_tactic(tokens, i, last)):
                mode, names = LINE, []
            elif mode in (TEXT, INSTANCE) or t in STOPS:
                if its == "{" and tokens[i + 1] in "|:∈/":  # {x | …}
                    bind(t)
                elif not (its == "by" or t in ALSO and is_tactic(tokens, i, last)):
                    uses.append(i)
                mode = TEXT if mode in (HEAD, RUN, LINE) else mode
            else:
                names.append(t)
                bind(t)
        elif t in BINDERS:
            mode, names = RUN, []
        elif t in OPENERS:
            stack.append((mode, names, bar, typed, i))
            mode = TEXT if mode in (TEXT, INSTANCE) else BRACKET[t]
            names, bar, typed = [], None, 0
        elif t in CLOSERS:
            if stack:
                mode, names, bar, typed, start = stack.pop()
                closed = (start, i)
        elif t == ":" or t == ":=" and mode == LINE:
            if uses and uses[-1] == last and (mode == INSTANCE or before >= 0 and
                                              tokens[before] in NAMING):
                names = [tokens[uses.pop()]]  # [inst : …] and `if h : …`
                bind(names[0])
            elif mode == LINE and its in THIS:
                names = ["this"]
                bind("this")
            for x in names:
                bound[x][-1] = i + 1 if t == ":" else -(i + 1)
            typed += mode == RUN
            names, mode = [], TEXT
        elif t == "|":
            bar = len(uses) if mode == TEXT else None
        elif t == "=>" or t == "↦":
            if mode == TEXT and typed:
                typed -= 1
            elif mode == TEXT and bar is not None:  # | succ n => …
                for k in uses[bar:]:
                    bind(tokens[k])
                del uses[bar:]
            mode, bar = TEXT if mode in (HEAD, RUN, LINE) else mode, None
        elif t == ",":
            if mode == TEXT and typed:
                typed -= 1
            mode = TEXT if mode in (HEAD, RUN, LINE) else mode
        elif mode in (HEAD, RUN, LINE) and (names or t not in "!'⁻"):
            typed += mode == RUN and t != ":="
            mode = TEXT
        before, last = last, i
    return uses, loose, bound


def is_tactic(tokens, i, last):
    """Whether the name at i, which a tactic has too, stands where a tactic begins: after the one
    at last, on a new line that goes on with nothing, or after a symbol that one follows."""
    its = tokens[last] if last >= 0 else ""
    if tokens[i - 1] == "\n":
        return its[:1] in STARTS or its in CLOSERS or its in ("·", ";") or its.isdigit()
    if its == "=>":
        return tokens[i + 1:i + 2] in ([], ["\n"])
    return its in ("·", ";", "try", "all_goals", "any_goals", "repeat") or (
        its == ">" and tokens[last - 1] == ";")


def find(tokens, marks, i=0):
    """The place of the first of the marks from i on that's in no bracket, or the end."""
    depth = 0
    for k in range(i, len(tokens)):
        t = tokens[k]
        if t in OPENERS:
            depth += 1
        elif t in CLOSERS:
            depth -= 1
            if depth < 0:
                return k
        elif depth == 0 and t in marks:
            return k
    return len(tokens)


def head(tokens, i, value=False, inside=False):
    """What heads the type that begins at i, or the value: whether it's a value, a name, and the
    fields taken of it after that, as in `(f x).g`. "" if a symbol heads it, as in `a = b`, and
    None if the text doesn't say, as in `by simp`. A value in no bracket ends with its line."""
    name, fields, symbol = None, [], False
    first = at = -1  # where a name that heads it stands, and where that ends, with its fields
    a_type = not value
    while i < len(tokens):
        t = tokens[i]
        if t in OPENERS:
            end = find(tokens, (), i + 1)
            if name is None and not symbol:
                its = head(tokens, i + 1, value, True) if t == "(" else None
                if its:
                    value, name, fields, at = its[0], its[1], list(its[2]), end
                elif value:
                    return None
                else:
                    symbol = True
            i = end + 1
            continue
        if t in CLOSERS or t in (":=", "=>", "·", ";", ",", "$") or t in STOPS:
            break
        if t == "∀" or t == "→":  # what comes after it counts
            i = find(tokens, ",", i) if t == "∀" else i
            name, fields, symbol = None, [], False
        elif t == ":":
            if value:  # (x : T)
                return head(tokens, i + 1)
            break  # the next field's
        elif t == "\n":
            if name and value and not inside:
                break
        elif t in BINDERS or t in NOTHING:
            if name is None:
                return None if value or t in NOTHING else ""
            break
        elif t == "." and name and at == i - 1 and i + 1 < len(tokens):
            after = tokens[i + 1]
            if after.isdigit():  # h.2, which can be of any type
                fields, at, i = fields + [""], i + 1, i + 1
            elif at != first and after[0] in STARTS:
                fields, at, i = fields + after.split("."), i + 1, i + 1
        elif t[0] in STARTS:
            if name is None:
                if i and tokens[i - 1] == ".":  # .inl x
                    return None
                name, at, first = t, i, i
        elif tokens[i:i + 2] == ["|", ">"]:  # f x |>.g
            at, i = i + 1, i + 1
        elif tokens[i:i + 2] == ["<", "|"]:
            break
        elif t not in PLAIN and not t.isdigit():
            symbol = True
        i += 1
    if symbol or a_type and fields:
        return None if value or fields else ""
    return name and (value, name, fields)


class Scope:
    """Where a piece of a file stands: the namespaces around it, the ones it opens, and what its
    variables and its local notations stand for."""
    __slots__ = ("spaces", "opens", "stands", "signs", "always", "bases", "known")

    def __init__(self, spaces=(), opens=(), stands=None, signs=(), always=()):
        self.spaces = spaces  # the namespaces' parts, from the outside in
        self.opens = opens  # of each `open`: the namespaces around it, its name, and what of it
        # Of each variable, and of each notation that's a name: what heads its type, or what it
        # stands for, as head() gives it, and the names it brings.
        self.stands = stands or {}
        self.signs = signs  # of each other notation: its signs, and the names it brings
        self.always = always  # the variables of `include`
        self.bases, self.known = None, {}  # kept by Proof

    def but(self, **changes):
        now = {k: getattr(self, k) for k in ("spaces", "opens", "stands", "signs", "always")}
        return Scope(**{**now, **changes})


class Decl:
    """A declaration: what it is, where it stands, and its text after its name."""
    __slots__ = ("module", "name", "kind", "line", "end", "scope", "private", "protected", "parts",
                 "text", "order", "types", "ups", "says")

    def __init__(self, **its):
        self.types, self.ups, self.says = {}, None, {}  # kept by Proof
        for k, v in its.items():
            setattr(self, k, v)


def quiet(text):
    """The text with what its strings hold blanked, at the same places, so that no word in one is
    taken for a name."""
    return STRING.sub(lambda m: m.group() if m.group()[0] == "'" else
                      '"' + re.sub(r"[^\n]", " ", m.group()[1:-1]) + '"', text)


def fields_in(text):
    """A structure's fields: the match of each run of them that shares a type."""
    begin = re.search(r"\bwhere\b|:=", text)
    found = list(FIELD.finditer(text, begin.end())) if begin else []
    least = min((len(m.group(1)) for m in found), default=0)
    return [m for m in found if len(m.group(1)) == least]


def parts_of(kind, text):
    """The names that a type brings with it: its constructors, or its fields."""
    if kind == "inductive":
        return CONSTRUCTOR.findall(text)
    return ["mk"] + [n for m in fields_in(text) for n in m.group(2).split()]


def opened(scope, text):
    """What an `open` opens: of each namespace its name, what alone it opens, each under the name
    it gets, and what it hides."""
    if text.split(None, 1)[:1] == ["scoped"]:
        return ()
    text = ONE_MORE.sub("", text)
    alone = re.search(r"\(([^)]*)\)|\brenaming\b(.*)", text, re.S)
    hidden = re.search(r"\bhiding\b(.*)", text, re.S)
    names = re.findall(NAME, re.split(r"\(|\brenaming\b|\bhiding\b", text)[0])
    only = None
    if alone:
        given = re.findall(NAME, alone.group(1) or alone.group(2))
        only = (dict(zip(given, given)) if alone.group(1) is not None
                else dict(zip(given[1::2], given[::2])))
    hides = frozenset(re.findall(NAME, hidden.group(1))) if hidden else frozenset()
    return tuple((scope.spaces, n, only, hides) for n in names)


def variables(scope, text):
    """The scope after a `variable`: each name with the first name of its type, and the names its
    type uses. An instance's are kept with the last variable it's about."""
    stands, tokens = dict(scope.stands), TOKEN.findall(text)
    depth, start = 0, 0
    for i, t in enumerate(tokens):
        if t in OPENERS:
            start = i if depth == 0 else start
            depth += 1
        elif t in CLOSERS:
            depth -= 1
            if depth:
                continue
            its = tokens[start:i + 1]
            uses, _, bound = words(its, HEAD)
            uses = tuple(dict.fromkeys(its[k] for k in uses if its[k] not in bound))
            about = [u for u in uses if u in stands]
            if t == "]" and about:
                said, old = stands[about[-1]]
                stands[about[-1]] = said, old + uses
            for name, places in bound.items():
                begins = places[-1]
                if begins or name not in stands:
                    stands[name] = head(its, begins) if begins else None, uses
    return scope.but(stands=stands)


def notation(scope, text, with_strings):
    """The scope after a notation: its signs, and the names that what it stands for uses."""
    cut = text.find("=>")
    if cut < 0:
        return scope
    signs = tuple(s.strip("\" ") for s in STRING.findall(with_strings[:cut]))
    signs = tuple(s for s in signs if s)
    tokens = TOKEN.findall(text[cut + 2:])
    uses, _, bound = words(tokens)
    takes = set(re.findall(NAME, text[:cut]))
    uses = tuple(dict.fromkeys(tokens[k] for k in uses
                               if tokens[k] not in bound and tokens[k] not in takes))
    if len(signs) == 1 and re.fullmatch(NAME, signs[0]):
        return scope.but(stands={**scope.stands, signs[0]: (head(tokens, 0, True, True), uses)})
    return scope.but(signs=scope.signs + ((signs, uses),)) if signs else scope


def read(module, text):
    """What a file declares, in its order, its namespaces, and the names it writes after a dot,
    each with the first line that does."""
    with_strings = code_only(text)
    plain = quiet(with_strings)

    def a_command(m):
        """Whether it is one, and not a word in a proof, such as `open X in` before a tactic."""
        if not m.group(1):
            return True
        its = OPEN_IN.match(plain, m.start(3)) if m.group(3) == "open" else None
        return m.group(3) in LEMMAS + READ + SCOPES and (
            not its or bool(BEGINS.match(plain, its.end())))

    found = [m for m in COMMAND.finditer(plain) if a_command(m)]
    lines, at = [0], plain.find("\n")
    while at >= 0:
        lines.append(at + 1)
        at = plain.find("\n", at + 1)
    decls, spaces = [], set()
    scope, back, after = Scope(), [], None  # after: the scope once `open X in` is over
    line = 0
    for m, following in zip(found, found[1:] + [None]):
        word, stop = m.group(3), following.start() if following else len(plain)
        body = plain[m.end():stop]
        if word in SCOPES:
            if word in ("open", "export", "variable", "include") and ONE_MORE.search(body):
                after = after or scope
            first = body.split(None, 1)[0] if body.strip() else ""
            if word == "namespace":
                for part in first.split("."):
                    back.append(scope)
                    scope = scope.but(spaces=scope.spaces + (part,))
                    spaces.add(".".join(scope.spaces))
            elif word in ("section", "mutual"):
                named = body.split("\n", 1)[0].split() if word == "section" else ()
                back += [scope] * (len(named[0].split(".")) if named else 1)
            elif word == "end":
                named = body.split("\n", 1)[0].split()
                for _ in range(len(named[0].split(".")) if named else 1):
                    scope = back.pop() if back else scope
            elif word in ("open", "export"):
                scope = scope.but(opens=scope.opens + opened(scope, body))
            elif word == "variable":
                scope = variables(scope, body)
            elif word == "universe":
                scope = scope.but(stands={**scope.stands,
                                          **{u: (None, ()) for u in re.findall(NAME, body)}})
            else:
                scope = scope.but(always=scope.always + tuple(re.findall(NAME, body)))
            continue
        if word in NOTATION:
            scope = notation(scope, body, with_strings[m.end():stop])
            continue
        if word not in LEMMAS + READ:
            continue
        kind = CLASS_KIND.match(plain, m.end()) if word == "class" else None
        named = DECLARED.match(plain, kind.end() if kind else m.end(), stop)
        name = named.group(1) if named else None
        if name == "where":  # `instance where`? It has no name.
            name = None
        while line + 1 < len(lines) and lines[line + 1] <= m.start():
            line += 1
        last = line
        while last + 1 < len(lines) and lines[last + 1] < stop:
            last += 1
        text_from = named.end() if name else m.end()
        mine = scope
        if name and name.startswith("_root_."):
            name = name[len("_root_."):]
        elif name:
            inner = tuple(name.split(".")[:-1])
            mine = scope.but(spaces=scope.spaces + inner) if inner else scope
            name = ".".join(scope.spaces + (name,))
        said = plain[text_from:stop]
        for its in OPEN_IN.finditer(said):
            mine = mine.but(opens=mine.opens + opened(mine, its.group(1)))
        said = OPEN_IN.sub(lambda its: re.sub(r"[^\n]", " ", its.group()), said)
        modifiers = m.group(2).split()
        decls.append(Decl(module=module, name=name, kind=word, line=line + 1, end=last + 1,
                          scope=mine, private="private" in modifiers,
                          protected="protected" in modifiers, text=said,
                          parts=parts_of(word, said) if word in TYPES else ()))
        if after:
            scope, after = after, None
    written = {}
    for m in AFTER_DOT.finditer(plain):
        if m.group(1) not in written:
            written[m.group(1)] = bisect_right(lines, m.start())
    return decls, spaces, written


class Proof:
    """Every declaration in a file and in the files of the release that it imports, at any depth,
    each with its place: what it uses stands before it."""

    def __init__(self, lean_dir, start):
        self.decls, self.public, self.private, self.spaces = [], {}, {}, set()
        self.sees = {}  # of each file, itself and the files it imports, as bits
        self.last = {}  # the declarations with a last part, among them those with a field of it
        self.undecided = []
        written = {}
        for bit, (module, text, imports) in enumerate(closure(lean_dir, start)):
            self.sees[module] = 1 << bit
            for i in imports:
                self.sees[module] |= self.sees.get(i, 0)
            found, spaces, written[module] = read(module, text)
            self.spaces |= spaces
            for d in found:
                d.order = len(self.decls)
                self.decls.append(d)
                if d.name is not None:
                    self.name(d)
        # The last parts that Mathlib has too: a file writes them after a dot, though none of the
        # release's stands before that, in the file or in one that it imports.
        self.shared = {p for module, parts in written.items() for p, line in parts.items()
                       if p in self.last and not any(
                           x.line <= line if x.module == module else
                           self.sees[module] & self.sees[x.module] == self.sees[x.module]
                           for x in self.last[p])}

    def name(self, d):
        for name in [d.name] + [f"{d.name}.{p}" for p in d.parts]:
            if d.private:
                self.private[d.module, name] = d
            else:
                self.public.setdefault(name, d)
            space, _, part = name.rpartition(".")
            self.last.setdefault(part, []).append(d)
            while space and space not in self.spaces:
                self.spaces.add(space)
                space = space.rpartition(".")[0]

    def bases(self, scope):
        """Where a name is looked up: in the namespaces around it, from the inside out, then at the
        root, then in the opened ones, each with the names it opens alone and the ones it hides."""
        if scope.bases is None:
            around = [".".join(scope.spaces[:k]) for k in range(len(scope.spaces), -1, -1)]
            out = []
            for spaces, name, only, hides in scope.opens:
                inner = ([name[len("_root_."):]] if name.startswith("_root_.") else
                         [".".join(spaces[:k] + (name,)) for k in range(len(spaces), -1, -1)])
                more = [f"{base}.{name}" for base, _, _ in out]
                for base in [b for b in inner if b in self.spaces][:1] + more:
                    if base in self.spaces:
                        out.append((base, only, hides))
            scope.bases = [(b, None, ()) for b in around] + out
        return scope.bases

    def meant(self, name, d):
        """The declaration that a name written in d's text stands for, as Lean looks it up: the
        longest part of it that's declared counts, and the first base that has it. With it come
        the field or constructor of it that's meant, if any, and the parts left over."""
        known = d.scope.known
        if name not in known:
            root = name.startswith("_root_.")
            parts = (name[len("_root_."):] if root else name).split(".")
            out = []
            for k in range(len(parts), 0, -1):
                short = ".".join(parts[:k])
                for base, only, hides in [("", None, ())] if root else self.bases(d.scope):
                    if short in hides or only is not None and parts[0] not in only:
                        continue
                    its = only[parts[0]] + short[len(parts[0]):] if only else short
                    full = f"{base}.{its}" if base else its
                    hit = self.private.get((d.module, full)) or self.public.get(full)
                    if not hit or not self.can_see(d, hit):
                        continue
                    if hit.protected and hit.name == full and base and k == 1 and not only:
                        continue  # a protected name is written with its namespace
                    out.append((hit, full[len(hit.name) + 1:], parts[k:]))
            known[name] = out
        for hit, part, rest in known[name]:
            if hit.order <= d.order:  # not one that stands after d in its own file
                return hit, part, rest
        return None, "", []

    def owner(self, hit, part):
        """What `.part` belongs to, if it means hit: the type that hit's name begins with, or hit
        itself, if it's a field or a constructor of it."""
        its = self.public.get(hit.name[:-len(part) - 1]) if hit.name.endswith("." + part) else hit
        return its.order if its else None

    def can_see(self, d, hit):
        """Whether hit stands in d's file, or in one that d's file imports, where a private one
        can't be seen."""
        return d.module == hit.module or not hit.private and (
            self.sees[d.module] & self.sees[hit.module] == self.sees[hit.module])

    # A type is the declaration it's headed by, or the name alone if the release doesn't declare
    # it, "" if a symbol heads it, or None if it can't be told.

    def type_of(self, said, d, tokens, bound, place=0):
        """The type of what head() says, as it stands at a place in d's text."""
        if not said:
            return said
        value, name, fields = said
        first, *parts = name.split(".")
        mine = first in bound or first in d.scope.stands
        if not mine:
            hit, part, parts = self.meant(name, d)
        if value:
            t = self.type_at(first, place, d, tokens, bound) if mine else (
                self.type_from(hit, part) if hit else None)
            fields = parts + fields
        elif not mine:
            t = name if not hit else None if part or parts else hit
        elif parts:  # (x : S.T), where S has a type of its own
            t = self.type_at(first, place, d, tokens, bound)
            for f in parts[:-1]:
                t = self.member(t, f, d)[1]
            hit, part = self.field(t, parts[-1], d)
            t = None if part else hit
        else:  # a variable, or a notation that stands for a type
            said = None if first in bound else d.scope.stands[first][0]
            t = None
            if said and said[0]:
                t = self.type_of((False, *said[1:]), d, tokens, {**bound, first: []})
        for f in fields:
            t = self.member(t, f, d)[1]
        return t

    def type_at(self, name, place, d, tokens, bound):
        """The type of a name that d's text binds, as it stands at a place: the last one given to it
        before that, as in `∀ x : T, …`, also where `intro x` binds it again. Or the type of a
        variable."""
        if name not in bound:
            return self.type_of(d.scope.stands[name][0], d, tokens, {**bound, name: []})
        start = next((x for x in reversed(bound[name]) if 0 < abs(x) < place), 0)
        if not start:
            return None
        return self.type_of(head(tokens, abs(start), start < 0), d, tokens, bound, abs(start))

    def type_from(self, d, part=""):
        """The type of what a declaration stands for, or of a field or a constructor of it."""
        if part not in d.types:
            d.types[part] = None  # for a loop
            if d.kind in TYPES and not part:
                d.types[part] = ""
            elif d.kind == "inductive" or part == "mk":
                d.types[part] = d
            else:
                tokens, bound, start = self.inside(d)
                if part:
                    d.types[part] = self.type_at(part, len(tokens) + 1, d, tokens, bound)
                elif start:
                    said = head(tokens, abs(start), start < 0, True)
                    d.types[part] = self.type_of(said, d, tokens, bound)
        return d.types[part]

    def inside(self, d):
        """A declaration's tokens, the names that its own text binds before its type, and its
        fields, and where its type begins, or its value."""
        found = list(TOKEN.finditer(d.text))
        tokens, places = [m.group() for m in found], [m.start() for m in found]
        colon = find(tokens, (":", ":=", "where", "|"))
        bound = words(tokens[:colon], HEAD)[2]
        if d.kind in TYPES:
            for m in fields_in(d.text):
                start = find(tokens, ":", bisect_left(places, m.end(2))) + 1
                bound.update((name, [start]) for name in m.group(2).split())
        sign = tokens[colon:colon + 1]
        return tokens, bound, {":": colon + 1, ":=": -(colon + 1)}.get(sign[0], 0) if sign else 0

    def above(self, t):
        """The types whose fields t's have too: those it extends, or the one it's defined as."""
        if t.ups is None:
            t.ups, tokens, starts = [], TOKEN.findall(t.text), []
            if t.kind in TYPES:
                k = find(tokens, ("extends", "where", ":="))
                while tokens[k:k + 1] in (["extends"], [","]):
                    starts.append(k + 1)
                    k = find(tokens, (",", "where", ":="), k + 1)
            elif t.kind in DEFINITIONS:
                starts.append(find(tokens, ":=") + 1)
            bound = words(tokens[:starts[0] - 1], HEAD)[2] if starts else {}
            t.ups = [self.type_of(head(tokens, k), t, tokens, bound) for k in starts]
        return t.ups

    def member(self, t, part, d):
        """The declaration that `.part` means in d's text after something of type t, if it's the
        release's, and the type of what it gives."""
        hit, its = self.field(t, part, d)
        if hit:
            return hit, self.type_from(hit, its)
        if isinstance(t, str):
            return None, None if part in ANY or not part else ""
        # Where the type can't be told, the only declaration with such a name, if it isn't one that
        # Mathlib has too, or is short enough for it to have. For the others, uses() decides.
        if part not in self.shared:
            hits = [x for x in self.last.get(part, ()) if x.order < d.order and self.can_see(d, x)]
            if len(hits) == 1 and len(part) >= (6 if "_" in part else 10):
                its = "" if hits[0].name.endswith("." + part) else part
                return hits[0], self.type_from(hits[0], its)
            self.undecided += [(d, part, hits)] if hits else []
        return None, None

    def says(self, d, whole):
        """What a declaration's statement names, or its whole text, if it's a definition's."""
        if whole not in d.says:
            tokens = TOKEN.findall(d.text)
            if d.kind in LEMMAS or d.kind not in TYPES and not whole:
                tokens = tokens[:find(tokens, (":=",))]
            d.says[whole] = self.named(d, tokens)[0]
        return d.says[whole]

    def field(self, t, part, d, past=()):
        """What `.part` means after something of type t: a declaration, and the field of it."""
        if not t or not part:
            return None, ""
        if isinstance(t, str):
            hit, its, rest = self.meant(f"{t}.{part}", d)
            return (None, "") if rest else (hit, its)
        full = f"{t.name}.{part}"
        hit = self.private.get((d.module, full)) or self.public.get(full)
        if hit and hit.order <= d.order and self.can_see(d, hit):
            return hit, part if hit is t else ""
        for up in self.above(t):
            if up and up is not t and up not in past:
                hit, its = self.field(up, part, d, past + (t,))
                if hit:
                    return hit, its
        return None, ""

    def uses(self, d):
        """The declarations that d's text uses."""
        found, undecided = self.named(d, TOKEN.findall(d.text))
        # Of the declarations with a name, the only one whose type is at hand: named in d's text, or
        # in the statement of something it uses, or else in a definition that it uses.
        seen = list(found)
        for whole in (False, True) if undecided else ():
            near = set(seen).union(*(self.says(self.decls[u], whole) for u in seen))
            for part, hits in undecided:
                its = [x for x in hits if self.owner(x, part) in near]
                if len(its) == 1:
                    found[its[0].order] = None
                    hits.clear()
        found.pop(d.order, None)
        return list(found)

    def named(self, d, tokens):
        """The declarations that d's text uses, or a beginning of it, and for each name after a dot
        that could mean some of them, that name and those."""
        names, loose, bound = words(tokens, HEAD)
        if d.kind in TYPES:
            bound.update(self.inside(d)[1])
        for p in d.parts:
            bound.setdefault(p, [0])
        found, stands = {}, d.scope.stands

        def follow(t, parts):
            for part in parts:
                hit, t = self.member(t, part, d)
                if hit:
                    found[hit.order] = None

        def take(name):
            hit, part, rest = self.meant(name, d)
            if hit:
                found[hit.order] = None
                if rest:
                    follow(self.type_from(hit, part), rest)

        todo = list(d.scope.always) if d.kind in LEMMAS else []
        for signs, its in d.scope.signs:
            if all(s in d.text for s in signs):
                todo += its
        # Each name once, but for those that the text binds: they can change.
        for i in names:
            name = tokens[i]
            first, _, rest = name.partition(".")
            if first not in bound:
                todo.append(name)
            elif rest:
                follow(self.type_at(first, i, d, tokens, bound), rest.split("."))
        done = {}
        for name in todo:
            if name in done:
                continue
            done[name] = None
            first, _, rest = name.partition(".")
            if first not in stands:
                take(name)
                continue
            said, its = stands[first]
            if first not in done or not rest:
                todo += its
                done[first] = None
            if rest:
                follow(self.type_at(first, 0, d, tokens, {}), rest.split("."))
        for i, of in loose:
            said = None if of is None else head(tokens, of + 1, True, True)
            follow(self.type_of(said, d, tokens, bound, i), tokens[i].split("."))
        undecided, self.undecided = [(part, h) for x, part, h in self.undecided if x is d], []
        return found, undecided


def closure(lean_dir, start):
    """The file of a module, and the release's files that it imports, at any depth, each after
    those it imports: its module, its text and its imports."""
    def open_file(module):
        path = os.path.join(lean_dir, *module.split(".")) + ".lean"
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        return module, text, header_imports(text)

    begun, todo = {start}, [(open_file(start), 0)]
    if todo[0][0] is None:
        sys.exit(f"structure.py: {start} isn't in the checkout")
    while todo:
        file, at = todo.pop()
        for k in range(at, len(file[2])):
            if file[2][k] not in begun:
                begun.add(file[2][k])
                found = open_file(file[2][k])
                if found:
                    todo += [(file, k + 1), (found, 0)]
                    break
        else:
            yield file


def main_steps(part, kids, tops, theorems, size):
    """The main steps, each with the step it's under. From the theorems up, where the proof forks,
    each part that's large enough is a step, the largest first."""
    def through(d):
        """Past a declaration that hands nearly all of its part on to a single other one."""
        while kids[d] and part[kids[d][0]] >= max(LEAST, PASSED_ON * part[d]):
            d = kids[d][0]
        return d

    least = max(LEAST, math.ceil(SHARE * size))
    steps, todo = [], []
    for d in tops:
        if d in theorems:
            todo += [(through(k), None) for k in kids[through(d)] if part[k] >= least]
        elif part[d] >= least:
            todo.append((through(d), None))
    while todo and len(steps) < MOST_STEPS:
        todo.sort(key=lambda x: -part[x[0]])
        d, under = todo.pop(0)
        steps.append((d, under))
        todo += [(through(k), len(steps) - 1) for k in kids[d] if part[k] >= least]
    return steps


def by_level(levels):
    """How many there are at each level, from the first level that has any: it, then the counts."""
    if not levels:
        return []
    first = min(levels)
    return [first] + [levels.count(k) for k in range(first, max(levels) + 1)]


def to_read(lean_dir, name, theorems):
    """What the theorems' statements leave for a person to read: the full name, or None, of each
    definition, type and instance in the file that Comparator takes the statements from, and of
    the ones they use in the release's files that it imports."""
    module = f"ComparatorChallenges.{name}"
    proof = Proof(lean_dir, module)
    with open(os.path.join(lean_dir, "ComparatorChallenges", name + ".lean"),
              encoding="utf-8", errors="replace") as f:
        names = [d["name"] for d in declarations(f.read())["declarations"] if d["kind"] in READ]
    if len(proof.sees) > 1:
        start = [d.order for d in proof.decls if d.module == module
                 and (d.kind in READ or d.name in theorems)]
        names += [proof.decls[d].name for d in walk(proof, start)
                  if proof.decls[d].module != module and proof.decls[d].kind in READ]
    return names


def walk(proof, start):
    """What each declaration uses, for those in start and everything they rest on."""
    uses = {d: None for d in start}
    todo = list(uses)
    for d in todo:
        uses[d] = proof.uses(proof.decls[d])
        for u in uses[d]:
            if u not in uses:
                uses[u] = None
                todo.append(u)
    return uses


def outline(lean_dir, challenge):
    """One challenge's entry in the output."""
    name, proof = challenge["name"], Proof(lean_dir, challenge["solutionModule"])
    missing = [t for t in challenge["theorems"] if t not in proof.public]
    if missing:
        sys.exit(f"structure.py: {name}'s solution doesn't declare {', '.join(missing)}")
    theorems = [proof.public[t].order for t in challenge["theorems"]]
    last = max(theorems)
    asked = [n and proof.public.get(n) for n in to_read(lean_dir, name, challenge["theorems"])]
    reading = dict.fromkeys(d.order for d in asked if d and d.order < last)
    unplaced = len(asked) - len(reading)  # an instance with no name, mostly
    uses = walk(proof, theorems + list(reading))
    # What a person reads stands at least a step above a theorem, whether or not the text shows
    # that one uses it.
    uses[last] += [d for d in reading if d not in uses[last]]

    # A declaration only uses what stands before it, so going back from the last one, each comes
    # after all that use it. `gate` is the nearest one that everything which needs it goes through,
    # or TOP for none.
    order, top = sorted(uses, reverse=True), len(proof.decls)
    level, users = dict.fromkeys(order, 0), {d: [] for d in order}
    for d in order:
        for u in uses[d]:
            level[u] = max(level[u], level[d] + 1)
            users[u].append(d)
    gate = {}
    for d in order:
        a = top if d in theorems else None
        for b in users[d]:
            a = b if a is None else a
            while a != b:
                a, b = (gate[a], b) if a < b else (a, gate[b])
        gate[d] = top if a is None else a
    part, kids = dict.fromkeys(order, 1), {d: [] for d in order}
    for d in reversed(order):
        if gate[d] != top:
            part[gate[d]] += part[d]
            kids[gate[d]].append(d)
    for k in kids.values():
        k.sort(key=lambda d: (-part[d], d))
    tops = sorted(d for d in order if gate[d] == top)
    steps = main_steps(part, kids, tops, set(theorems), len(order))

    number, owner = {d: i for i, (d, _) in enumerate(steps)}, {}
    for d in order:
        owner[d] = number.get(d, owner.get(gate[d]))

    def rests_on(d):
        seen, todo = {d}, [d]
        for x in todo:
            new = [u for u in users[x] if u not in seen]
            seen.update(new)
            todo += new
        return len(seen) - 1

    def place(d):
        d = proof.decls[d]
        return {"module": d.module, "line": d.line, "end": d.end}

    levels = Counter(level.values())
    levels[1] += unplaced
    lemmas = sum(1 for d in order if proof.decls[d].kind in LEMMAS and d not in theorems)
    return {
        "name": name, "theorems": [place(d) for d in theorems], "lemmas": lemmas,
        "definitions": len(order) - lemmas - len(theorems) + unplaced,
        "levels": [levels[k] for k in range(max(levels) + 1)],
        "reading": by_level([level[d] for d in reading] + [1] * unplaced),
        "steps": [{"name": proof.decls[d].name, **place(d), "level": level[d], "gathers": part[d],
                   "falls": rests_on(d), "under": under,
                   "own": by_level([level[x] for x in order if owner[x] == i])}
                  for i, (d, under) in enumerate(steps)],
    }


def one(job):
    return outline(*job)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("lean_dir")
    parser.add_argument("data")
    parser.add_argument("--check", nargs="+", metavar=("FILE", "NAME"))
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    lean_dir = os.path.abspath(args.lean_dir)
    if os.name == "nt":
        lean_dir = "\\\\?\\" + lean_dir  # some of the release's paths pass Windows' limit
    with open(args.data, encoding="utf-8") as f:
        catalogue = json.load(f)
    if catalogue["source"]["commit"] != COMMIT:
        sys.exit(f"structure.py: the catalogue is for {catalogue['source']['commit']}, "
                 f"not the pin {COMMIT}")
    challenges = {c["name"]: c for c in catalogue["challenges"]}
    names = args.check[1:] if args.check else list(challenges)
    unknown = [n for n in names if n not in challenges]
    if unknown:
        sys.exit(f"structure.py: not in the catalogue: {', '.join(unknown)}")
    with Pool(args.jobs) as pool:
        made = dict(zip(names, pool.imap(one, [(lean_dir, challenges[n]) for n in names])))
    if args.check:
        with open(args.check[0], encoding="utf-8") as f:
            there = {c["name"]: c for c in json.load(f)["challenges"]}
        differ = [n for n in names if there.get(n) != made[n]]
        for n in names:
            print(f"{'FAIL' if n in differ else 'ok'}: {n}")
        sys.exit(1 if differ or not names else 0)
    # A line for each challenge, so that a change to one shows as one.
    source = {"repository": REPOSITORY, "commit": COMMIT,
              "read": "as text: the .lean files under lean/ that the challenges' statements and "
                      "solutions import, at any depth"}
    print("{")
    for key, value in (("source", source), ("generatedBy", "pilot/structure.py")):
        print(f' "{key}": {json.dumps(value)},')
    print(' "challenges": [')
    print(",\n".join("  " + json.dumps(made[n], ensure_ascii=False, separators=(",", ":"))
                     for n in names))
    print(" ]\n}")


if __name__ == "__main__":
    main()
