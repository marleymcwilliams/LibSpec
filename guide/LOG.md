# Decision log

Reversible decisions Claude Code made without asking (CLAUDE.md, "When to ask the human"), newest first, in the form [CONVENTIONS.md](CONVENTIONS.md#the-guides-records) gives.

The log restarted on 2026-11-28. Every earlier entry is in the log as it stood at `3b481d5` ([on GitHub](https://github.com/marleymcwilliams/LibSpec/blob/3b481d5e951bb30300195598e9dada5a753ab61c/guide/LOG.md)); offline, `git show 3b481d5e951bb30300195598e9dada5a753ab61c:guide/LOG.md`.

## 2026-12-04

### Shard runs count only on commits `main` has been at (#NNN)

- **Decided:** `pilot/shard_results.py` stops unless a run's commit is on `main`'s first-parent line.
- **Why:** a branch's own commits, even merged ones, may hold unreviewed scripts; v1.2's nine runs all pass it.
- **To undo:** it weakens a check, so queue it in `guide/QUEUE.md` first.

## 2026-12-03

### Results come from Comparator's verdict file, not its log (#156)

- **Decided:** results come from a verdict Comparator writes outside the sandbox, never its log; Lean's kernel out of stack is a build error.
- **Why:** an outside review of `752b6ba` found that a build's line in the log could turn an unknown into a rejection.
- **To undo:** it weakens a check, so queue it in `guide/QUEUE.md` first.

## 2026-12-02

### The checks read the Lean before it's built, and the audit reaches every declaration (#154)

- **Decided:** the checks that need no build run before `lake build`, a scan reads all of `lean/` for code that runs while it builds, and the axiom audit sweeps every module under `JSG/`, every declaration, and how each is compiled.
- **Why:** an outside review's red team, of `752b6ba`, found ways for a change to LibSpec's Lean to pass every automated check, so that review alone stopped them.
- **To undo:** dropping any part weakens a check, so queue it in `guide/QUEUE.md` first.

### The pilot's collectors stop where they used to guess (#153)

- **Decided:** a challenge both accepted and rejected stops the pipeline, where the first result counted; a challenge naming no theorem is refused; `pilot/collect.py` stops on a withdrawal or link it can't read exactly; and a definition a challenge leaves to the solution is recorded.
- **Why:** an outside review's red team, of `752b6ba`, found each where a record could be wrong or silent. Only the last occurs in v1.2's data: ElementaryPositivity, accepted, leaves its witness to the solution. Refusing it would drop an acceptance that may be sound; that's for the statement's reviewer to judge.
- **To undo:** each weakens a check, so queue it in `guide/QUEUE.md` first.

## 2026-11-30

### Comparator's CI step fails on a frozen theorem without a proof (#146)

- **Decided:** `scripts/comparator.sh` fails when a theorem of `JSG.Statements` has no proof in `lean/JSG/Proofs/`, unless its `awaiting_proof` list names it; the list is empty, since all 39 are proved.
- **Why:** the step used to list such theorems and pass, so dropping an import from `lean/JSG/Solution.lean`, which has no code owner, took proofs out of Comparator's check with CI still green.
- **New statements:** a statements tag that adds theorems before their proofs names them in `awaiting_proof` in the same pull request, and each proof's pull request takes its name out, since a stale name fails too.
- **To undo:** it weakens a check, so queue it in `guide/QUEUE.md` first, then restore the step as it was at `cf68a36`.
