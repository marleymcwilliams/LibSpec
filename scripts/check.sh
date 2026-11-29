#!/usr/bin/env bash
# Build, forbidden-token scan, axiom audit, statements-unchanged check, CODEOWNERS check, archive
# check, the pilot's Python tests, links, and word budgets.
# Runs locally (Git Bash on Windows) and in CI. Exits non-zero on any failure.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
lean_dir="$root/lean"
fail=0

step() { printf '\n== %s\n' "$1"; }

step "Build"
(cd "$lean_dir" && lake build)

step "Forbidden tokens in Proofs, Lemmas, Tests, Harness and Pilot, and Gate.lean"
dirs=()
for d in Proofs Lemmas Tests Harness Pilot; do
  if [ -d "$lean_dir/JSG/$d" ]; then dirs+=("$lean_dir/JSG/$d"); fi
done
# The harness's entry point sits beside the checks in lean/, outside those directories.
if [ -f "$lean_dir/Gate.lean" ]; then dirs+=("$lean_dir/Gate.lean"); fi
pattern='\bsorry\b|\badmit\b|native_decide|decide \+native|^[[:space:]]*axiom[[:space:]]'
if grep -rnE --include='*.lean' "$pattern" "${dirs[@]}"; then
  echo "FAIL: forbidden token found"
  fail=1
else
  echo "ok"
fi

step "Axiom audit (lean/AxiomAudit.lean)"
if out="$(cd "$lean_dir" && lake env lean AxiomAudit.lean 2>&1)"; then
  printf '%s\n' "$out"
  # Join wrapped lines, then pull out every axiom named in a "depends on axioms: [...]" list.
  bad="$(printf '%s\n' "$out" | tr '\n' ' ' \
    | grep -oE 'depends on axioms: \[[^]]*\]' \
    | sed -E 's/.*\[(.*)\]/\1/' | tr ',' '\n' | sed -E 's/^ +| +$//g' \
    | grep -vxE 'propext|Classical\.choice|Quot\.sound' | sort -u || true)"
  if [ -n "$bad" ]; then
    echo "FAIL: disallowed axioms:"
    printf '  %s\n' $bad
    fail=1
  else
    echo "ok"
  fi
else
  printf '%s\n' "$out"
  echo "FAIL: AxiomAudit.lean did not compile"
  fail=1
fi

# Every file the statements' meaning depends on: Statements.lean, each project
# module it imports (transitively; a missing one is still listed, so deleting it
# shows up in the diff), the Lean toolchain, the Mathlib pin and the lakefile.
statement_files() {
  local queue=(JSG.Statements) seen=" " mod file imp
  while [ "${#queue[@]}" -gt 0 ]; do
    mod="${queue[0]}"
    queue=("${queue[@]:1}")
    case "$seen" in *" $mod "*) continue ;; esac
    seen="$seen$mod "
    file="lean/${mod//.//}.lean"
    echo "$file"
    [ -f "$root/$file" ] || continue
    while read -r imp; do
      case "$imp" in JSG | JSG.*) queue+=("$imp") ;; esac
    done < <(sed -nE 's/^[[:space:]]*((public|private)[[:space:]]+)?(meta[[:space:]]+)?import[[:space:]]+(all[[:space:]]+)?([^[:space:]]+).*/\5/p' "$root/$file")
  done
  printf '%s\n' lean/lean-toolchain lean/lake-manifest.json lean/lakefile.toml
}

# Diffs the covered files against the latest statements-v* tag. origin is asked too:
# once a tag exists there, a clone that lacks it fails here instead of skipping.
# CI must be able to reach origin.
statements_check() {
  local local_tag remote_tag="" remote_out remote_ok=1
  local_tag="$(git -C "$root" tag -l 'statements-v*' | sort -V | tail -n 1)"
  if remote_out="$(git -C "$root" ls-remote --tags --refs origin 'statements-v*' 2>/dev/null)"; then
    remote_tag="$(printf '%s\n' "$remote_out" | sed -n 's#.*refs/tags/##p' | sort -V | tail -n 1)"
  else
    remote_ok=0
  fi
  if [ "$remote_ok" -eq 1 ] && [ "$remote_tag" != "$local_tag" ]; then
    echo "FAIL: origin's latest statements tag is '${remote_tag:-none}' but this clone's is '${local_tag:-none}'; fetch tags (git fetch --tags) or push the tag"
    return 1
  fi
  if [ -z "$local_tag" ]; then
    if [ "$remote_ok" -eq 0 ] && [ -n "${CI:-}" ]; then
      echo "FAIL: CI couldn't ask origin for statements tags, so it can't tell 'not frozen yet' from 'tags missing'"
      return 1
    fi
    echo "skipped: no statements-v* tag yet; once one exists, a missing tag fails. It will cover:"
    printf '  %s\n' "${covered[@]}"
    if [ "$remote_ok" -eq 0 ]; then echo "  (origin unreachable: checked local tags only)"; fi
    return 0
  fi
  if git -C "$root" diff --exit-code "$local_tag" -- "${covered[@]}"; then
    echo "ok ($local_tag): ${covered[*]}"
  else
    echo "FAIL: files the statements depend on differ from $local_tag"
    return 1
  fi
}

step "Statements unchanged since the latest statements-v* tag"
mapfile -t covered < <(statement_files)
statements_check || fail=1

# GitHub requires Marley's approval to merge a change to any path .github/CODEOWNERS lists, and
# CLAUDE.md's self-merge rule points to the same file, so the statements' files and the file
# itself must stay listed.
step "CODEOWNERS gives Marley the statements' files and itself (scripts/codeowners_check.py), and that check has teeth"
"${PYTHON:-python3}" "$root/scripts/codeowners_check.py" "$root/.github/CODEOWNERS" \
  "${covered[@]}" .github/CODEOWNERS || fail=1
bash "$root/scripts/test-codeowners-check.sh" || fail=1

step "No archive/, and SirusSC's files in fixtures/sirusc/ as at v1.1 (scripts/archive-check.sh), and that check has teeth"
bash "$root/scripts/archive-check.sh" || fail=1
bash "$root/scripts/test-archive-check.sh" || fail=1

# The pilot's Python, on synthetic input and with no network. The reading lists' and the results
# collector's tests also run in the shard workflow's self-test, but that runs only when started by
# hand or on a pull request that changes a path the workflow lists, and never on main.
step "The pilot's Python: the collectors' metamorphic tests (scripts/test_collect.py), and the reading lists' and the results collector's rules"
for t in test_collect.py test_reading_list.py test_shard_results.py; do
  "${PYTHON:-python3}" -B "$root/scripts/$t" || fail=1
done

step "Links, relative ones in the Markdown and permanent ones in every file, outside archive/ (scripts/check-links.py), and that check has teeth"
"${PYTHON:-python3}" "$root/scripts/check-links.py" "$root" || fail=1
bash "$root/scripts/test-check-links.sh" || fail=1

# Word budgets, so the docs an agent reads can't grow back unnoticed. Words are what `wc -w`
# counts in the C locale. STATEMENTS_REVIEW.md is exempt: it stays whole, and the frozen
# statements' section 17 cites it. Raising a budget weakens this check, so it goes in
# guide/QUEUE.md first (CLAUDE.md, "When to ask the human").
words() {
  local f w n=0
  for f in "$@"; do
    w="$(LC_ALL=C wc -w < "$f")" || return 1
    n=$((n + w))
  done
  echo "$n"
}
budget() {  # budget LIMIT NAME FILE...: fails if the files hold more than LIMIT words
  local limit="$1" name="$2" n
  shift 2
  n="$(words "$@")" || { echo "FAIL: couldn't count the words in $name"; return 1; }
  if [ "$n" -le "$limit" ]; then
    echo "ok: $name, $n words of $limit"
  else
    echo "FAIL: $name has $n words, over its budget of $limit: trim it, or queue a raise in guide/QUEUE.md"
    return 1
  fi
}

step "Word budgets for CLAUDE.md, guide/README.md, and guide/ without STATEMENTS_REVIEW.md, and that check has teeth"
# guide/'s files as git sees them: committed, staged, or untracked and not ignored. With -z, git
# doesn't quote a name such as one with an accent, which would hide its file from the count.
guide_docs=()
while IFS= read -r -d '' f; do
  if [ "$f" != guide/STATEMENTS_REVIEW.md ] && [ -f "$root/$f" ]; then guide_docs+=("$root/$f"); fi
done < <(git -C "$root" ls-files -z --cached --others --exclude-standard -- guide | LC_ALL=C sort -zu)
budget 1300 CLAUDE.md "$root/CLAUDE.md" || fail=1
budget 2000 guide/README.md "$root/guide/README.md" || fail=1
if [ "${#guide_docs[@]}" -gt 0 ]; then
  budget 22500 "guide/ without STATEMENTS_REVIEW.md (${#guide_docs[@]} files)" "${guide_docs[@]}" || fail=1
else
  echo "FAIL: git listed no files in guide/"
  fail=1
fi
n="$(LC_ALL=C wc -w < "$root/CLAUDE.md")" || n=0
if budget "$n" CLAUDE.md "$root/CLAUDE.md" > /dev/null &&
  ! budget "$((n - 1))" CLAUDE.md "$root/CLAUDE.md" > /dev/null; then
  echo "ok: a budget of CLAUDE.md's $n words passes it, and one of $((n - 1)) fails it"
else
  echo "FAIL: a word budget doesn't pass at its limit, or doesn't fail one word below it"
  fail=1
fi

echo
if [ "$fail" -ne 0 ]; then echo "check.sh: FAILED"; else echo "check.sh: passed"; fi
exit "$fail"
