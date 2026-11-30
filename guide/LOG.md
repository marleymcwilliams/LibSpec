# Decision log

Reversible decisions Claude Code made without asking (CLAUDE.md, "When to ask the human"), newest first, in the form [CONVENTIONS.md](CONVENTIONS.md#the-guides-records) gives.

The log restarted on 2026-11-28. Every earlier entry is in the log as it stood at `3b481d5` ([on GitHub](https://github.com/marleymcwilliams/LibSpec/blob/3b481d5e951bb30300195598e9dada5a753ab61c/guide/LOG.md)); offline, `git show 3b481d5e951bb30300195598e9dada5a753ab61c:guide/LOG.md`.

## 2026-11-30

### Comparator's CI step fails on a frozen theorem without a proof (#146)

- **Decided:** `scripts/comparator.sh` fails when a theorem of `JSG.Statements` has no proof in `lean/JSG/Proofs/`, unless its `awaiting_proof` list names it; the list is empty, since all 39 are proved.
- **Why:** the step used to list such theorems and pass, so dropping an import from `lean/JSG/Solution.lean`, which has no code owner, took proofs out of Comparator's check with CI still green.
- **New statements:** a statements tag that adds theorems before their proofs names them in `awaiting_proof` in the same pull request, and each proof's pull request takes its name out, since a stale name fails too.
- **To undo:** it weakens a check, so queue it in `guide/QUEUE.md` first, then restore the step as it was at `cf68a36`.
