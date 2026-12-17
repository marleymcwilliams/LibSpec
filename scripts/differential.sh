#!/usr/bin/env bash
# The executable gate's differential tests (guide/EXECUTABLE_GATE.md §2), after `lake build`:
#   1. the harness's golden examples, under the report command;
#   2. the corpus against its own answers, which round-trips every vector and answer
#      through the JSON and checks them against the twins, and must compare every vector;
#   3. SirusSC's code, which must disagree with the oracle exactly where its known defects
#      predict (`sirusModel`): the harness's own control;
#   4. that the diff refuses an answer file that is empty, answers nothing, gives an entry no
#      answer, leaves a vector out or lists one twice, so that neither the control nor any other
#      implementation can pass on nothing;
#   5. that report refuses a non-object, an unknown key (such as a misspelled leases) and a grade
#      with no axes, and that diff refuses a corpus vector whose lists don't line up;
#   6. that lean/JSG/Harness/corpus.json, the corpus as published for other implementations, is
#      byte for byte what `corpus` prints. When it isn't, and CORPUS_OUT names a folder, the
#      printed corpus is written there as corpus.json.
# The negative controls, each mutant caught by the corpus, are theorems in
# lean/JSG/Tests/Differential.lean, so `lake build` already checked them.
# Runs locally (Git Bash on Windows, with PYTHON=python) and in CI. Exits non-zero on any
# failure.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
lean_dir="$root/lean"
python="${PYTHON:-python3}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

step() { printf '\n== %s\n' "$1"; }
gate() { (cd "$lean_dir" && lake env lean --run Gate.lean "$@"); }

step "Golden examples (the report command)"
for input in "$lean_dir"/JSG/Harness/examples/*.json; do
  case "$input" in *.expected.json) continue ;; esac
  expected="${input%.json}.expected.json"
  gate report "$input" > "$work/out.json"
  "$python" - "$work/out.json" "$expected" <<'PY'
import json, sys
got, want = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:])
if got != want:
    sys.exit(f"FAIL: {sys.argv[2]}: got {json.dumps(got)}")
PY
  echo "ok: $(basename "$input")"
done

step "Corpus"
gate corpus > "$work/corpus.json"
"$python" -c 'import json, sys; print(len(json.load(open(sys.argv[1]))["vectors"]), "vectors")' \
  "$work/corpus.json"

step "The corpus against its own answers"
gate diff "$work/corpus.json" "$work/corpus.json" | tee "$work/self.json"
"$python" - "$work/self.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
if not (d["vectors"] > 0 and d["compared"] == d["vectors"] and d["skipped"] == 0):
    sys.exit(f"FAIL: compared {d['compared']} of the corpus's {d['vectors']} vectors")
print(f"ok: compared all {d['vectors']} vectors")
PY

step "SirusSC: disagreements exactly where its known defects predict"
"$python" "$root/scripts/sirusc_adapter.py" "$work/corpus.json" > "$work/sirusc.json"
gate diff "$work/corpus.json" "$work/sirusc.json" --expect sirus

step "The diff refuses answer files that would let the control pass on nothing"
"$python" - "$work/sirusc.json" "$work/corpus.json" "$work" <<'PY'
import json, sys
answers = json.load(open(sys.argv[1], encoding="utf-8"))["answers"]
# The oracle's own answers, which pass without a model, so only the rule can refuse them.
own = [{"id": v["id"], "answer": v["answer"]}
       for v in json.load(open(sys.argv[2], encoding="utf-8"))["vectors"]]
bad = {"empty": [], "all-null": [{"id": a["id"], "answer": None} for a in answers],
       "one-left-out": answers[:-1], "one-listed-twice": answers + answers[-1:],
       "one-without-answer": [{"id": own[0]["id"]}] + own[1:]}
for name, entries in bad.items():
    with open(f"{sys.argv[3]}/{name}.json", "w", encoding="utf-8") as f:
        json.dump({"answers": entries}, f)
PY
# model:name:reason. With SirusSC's model, and without one, as any other implementation runs it.
for case in "sirus:empty:must list every vector" \
    "sirus:all-null:has no answer, but the model has code for it" \
    "sirus:one-left-out:must list every vector" "sirus:one-listed-twice:must list every vector" \
    "none:all-null:every answer is null" "none:one-without-answer:has no \"answer\" key"; do
  model="${case%%:*}" rest="${case#*:}"
  name="${rest%%:*}" reason="${rest#*:}"
  flags=()
  if [ "$model" = sirus ]; then flags=(--expect sirus); fi
  if out="$(gate diff "$work/corpus.json" "$work/$name.json" ${flags[@]+"${flags[@]}"} 2>&1)"; then
    echo "FAIL: the diff passed an answer file that is $name, with model $model"
    exit 1
  fi
  if ! printf '%s\n' "$out" | grep -qF -- "$reason"; then
    printf '%s\n' "$out"
    echo "FAIL: the diff refused the $name answer file, with model $model, but for another reason"
    exit 1
  fi
  echo "ok: $name, model $model: $(printf '%s\n' "$out" | grep -F -- "$reason" | head -n 1)"
done

step "The harness refuses bad report and corpus inputs"
"$python" - "$lean_dir/JSG/Harness/examples/lease.json" \
    "$lean_dir/JSG/Harness/examples/accepted.json" "$work/corpus.json" "$work" <<'PY'
import copy, json, sys
lease = json.load(open(sys.argv[1], encoding="utf-8"))
accepted = json.load(open(sys.argv[2], encoding="utf-8"))
corpus = json.load(open(sys.argv[3], encoding="utf-8"))
work = sys.argv[4]

misspelled = {("lease" if k == "leases" else k): v for k, v in lease.items()}
empty_grade = {k: [] for k in accepted}

def drop_from(op, field):
    c = copy.deepcopy(corpus)
    for entry in c["vectors"]:
        if entry["vector"]["op"] == op:
            entry["vector"][field] = entry["vector"][field][:-1]
            return c
    sys.exit(f"FAIL: no {op} vector in the corpus")

for name, obj in (("report-non-object", []),
                  ("report-misspelled", misspelled),
                  ("report-empty", empty_grade),
                  ("corpus-short-threshold", drop_from("verdict", "thresholds")),
                  ("corpus-short-kind", drop_from("combine", "kinds"))):
    with open(f"{work}/{name}.json", "w", encoding="utf-8") as f:
        json.dump(obj, f)
PY
for case in "report:report-non-object:object expected" \
    "report:report-misspelled:unknown key in report input: lease" \
    "report:report-empty:the grade must have at least one axis" \
    "diff:corpus-short-threshold:verdict vector has" \
    "diff:corpus-short-kind:combine vector has"; do
  cmd="${case%%:*}" rest="${case#*:}"
  name="${rest%%:*}" reason="${rest#*:}"
  if [ "$cmd" = report ]; then
    args=(report "$work/$name.json")
  else
    args=(diff "$work/$name.json" "$work/corpus.json")
  fi
  if out="$(gate "${args[@]}" 2>&1)"; then
    echo "FAIL: gate $cmd passed a bad input ($name)"
    exit 1
  fi
  if ! printf '%s\n' "$out" | grep -qF -- "$reason"; then
    printf '%s\n' "$out"
    echo "FAIL: gate $cmd refused $name, but for another reason"
    exit 1
  fi
  echo "ok: $name: $(printf '%s\n' "$out" | grep -F -- "$reason" | head -n 1)"
done

step "The published corpus is what the harness prints"
if [ -f "$lean_dir/JSG/Harness/corpus.json" ] &&
    cmp -s "$work/corpus.json" "$lean_dir/JSG/Harness/corpus.json"; then
  echo "ok: lean/JSG/Harness/corpus.json is what Gate.lean corpus prints"
else
  if [ -n "${CORPUS_OUT:-}" ]; then
    mkdir -p "$CORPUS_OUT"
    cp "$work/corpus.json" "$CORPUS_OUT/corpus.json"
  fi
  echo "FAIL: lean/JSG/Harness/corpus.json is missing, or isn't what Gate.lean corpus prints:"
  echo "regenerate it as guide/README.md's Generated files says"
  exit 1
fi

echo
echo "differential.sh: passed"
