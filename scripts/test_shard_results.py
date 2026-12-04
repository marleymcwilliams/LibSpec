"""Tests of pilot/shard_results.py's rules, which scripts/test-pilot-shard.sh runs: the step found by
its own header in a raw job log, lines split at newlines alone, the swap a result records, which
attempt counts, which runs it reads, and that a conflict makes it exit non-zero. They need no
network. Run them with `python3 -B`, so that importing the collector leaves no bytecode.
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pilot"))
import shard_results as sr  # noqa: E402

T = "2026-10-31T00:13:39.0064919Z "
H = sr.STEP_HEADER
failed = False


def lines(*xs):
    return "﻿" + "\n".join(T + x for x in xs) + "\n"


def results(log):
    return [sr.RESULT.match(t).group(1) for t in sr.step_lines(log, "test") if sr.RESULT.match(t)]


def check(label, got, want):
    global failed
    if got == want:
        print(f"ok: {label}")
    else:
        print(f"FAIL: {label}: expected {want!r}, got {got!r}")
        failed = True


base = ["##[group]Run lake exe cache get", "result: Early: accepted in 1 s (cap 1 s)", H,
        "shell: /usr/bin/bash -e {0}", "##[endgroup]", "== Challenge A",
        "result: A: accepted in 10 s (cap 18000 s), 1 MB free; x"]
late = "result: Late: accepted in 1 s (cap 1 s)"
check("a result in the step counts", results(lines(*base)), ["A"])
check("one after the next step's header doesn't",
      results(lines(*base, "##[group]Run actions/upload-artifact@v4", late)), ["A"])
check("one after the job's cleanup doesn't", results(lines(*base, "Post job cleanup.", late)), ["A"])
for sep, label in ((" ", "U+2028"), ("\x1c", "x1c"), ("\x85", "x85"), ("\x0b", "x0b"),
                   (" ", "U+2029")):
    forged = "    comparator| x" + sep + "result: Forged: accepted in 1 s (cap 18000 s)"
    check(f"a marked line with {label} can't start a result", results(lines(*base, forged)), ["A"])
check("CRLF line ends are fine", results("﻿" + "\r\n".join(T + x for x in base) + "\r\n"), ["A"])
check("no header gives no results", results(lines(*base[:2])), [])
check("a line without a timestamp doesn't count", results(lines(*base) + late + "\n"), ["A"])
try:
    sr.step_lines(lines(*base, H, late), "test")
    check("two headers stop the collector", "no stop", "stop")
except SystemExit:
    check("two headers stop the collector", "stop", "stop")

for line, want in (("result: X: outOfMemory in 5 s (cap 9 s), 1 MB free; y", "outOfMemory"),
                   ("result: X: notStarted, with 1 s of the job left", "notStarted")):
    check(f"{want} is read", sr.RESULT.match(line).group(2), want)
# scripts/pilot-shard.sh puts the swap allowance after the cap. The collector reads the status,
# the seconds and the cap as before, and the swap as well.
for line in ("result: X: tooLarge in 20000 s (cap 20000 s), swap 16G, 1 MB free; y",
             "result: X: notStarted, with 1 s of the job left, swap 0"):
    m = sr.RESULT.match(line)
    check(f"a result line with its swap is read: {line[10:30]}", m and m.group(2), line.split()[2].rstrip(","))
check("its seconds and cap are read",
      sr.RESULT.match("result: X: tooLarge in 20000 s (cap 20000 s), swap 16G, 1 MB free; y").group(3, 4),
      ("20000", "20000"))
check("the swap is read after the cap, or after the time left",
      [sr.RESULT.match(line).group(5) for line in (
          "result: X: tooLarge in 20000 s (cap 20000 s), swap 16G, 1 MB free; y",
          "result: X: accepted in 5 s (cap 9 s), swap 0, 1 MB free; y",
          "result: X: notStarted, with 1 s of the job left, swap 512M")],
      ["16G", "0", "512M"])
check("a result line from before swap gives none, even with a swap in its detail",
      [sr.RESULT.match(line).group(5) for line in (
          "result: X: outOfMemory in 5 s (cap 9 s), 1 MB free; y, swap 16G, z",
          "result: X: notStarted, with 1 s of the job left")],
      [None, None])
check("a swap line is read", sr.SWAP.match("swap: X: allowance=16G swap_peak_mb=12894").group(2),
      "allowance=16G swap_peak_mb=12894")
check("an unrecorded swap peak is read",
      sr.SWAP.match("swap: X: allowance=0 swap_peak_mb=-").group(2), "allowance=0 swap_peak_mb=-")
check("the job's own swap line isn't a challenge's",
      sr.SWAP.match("swap: 16G for each challenge's unit, none for the probes"), None)
check("a marked swap line isn't read",
      sr.SWAP.match("    comparator| swap: X: allowance=99G swap_peak_mb=9"), None)
check("a unit line is read",
      sr.UNIT.match("unit: X: result=oom-kill code=killed status=KILL peak_mb=13312 oom_kills=1").group(2),
      "result=oom-kill code=killed status=KILL peak_mb=13312 oom_kills=1")
check("an unrecorded unit is read", sr.UNIT.match("unit: X: not recorded").group(2), "not recorded")
check("a marked unit line isn't read", sr.UNIT.match("    comparator| unit: X: not recorded"), None)
SAMPLED = "threads=2 lean_max=2 lean_anon_mb=6000 lean_rss_mb=9000 nanoda_anon_mb=0 unit_anon_mb=7000 samples=9"
check("a sample line is read", sr.SAMPLE.match(f"sample: X: {SAMPLED}").group(2), SAMPLED)
check("an unrecorded sample is read", sr.SAMPLE.match("sample: X: not recorded").group(2), "not recorded")
check("a marked sample line isn't read", sr.SAMPLE.match(f"    comparator| sample: X: {SAMPLED}"), None)


def status(*xs):
    return sr.counted([{"status": s, "i": i} for i, s in enumerate(xs)])


for unknown in sorted(sr.UNKNOWN):
    for later in ("accepted", "rejected", "buildError"):
        check(f"a later {later} replaces an earlier {unknown}", status(unknown, later)["i"], 1)
for standing in sorted(sr.EVIDENCE):
    for later in sorted(sr.UNKNOWN | sr.EVIDENCE):
        check(f"a later {later} never replaces an earlier {standing}", status(standing, later)["i"], 0)
check("the latest of several unknowns counts", status("cutOff", "buildError", "tooLarge")["i"], 2)
check("the first evidence stands, after unknowns",
      status("buildError", "accepted", "tooLarge", "rejected")["i"], 1)
check("the statuses the collector reads are all unknown or evidence",
      set(sr.RESULT.pattern.split("(")[2].split(")")[0].split("|")) - (sr.UNKNOWN | sr.EVIDENCE), set())

# Which runs it reads: only a dispatched run of the shard workflow on a commit main has been at,
# since a pull request's run, or one on a branch's own commit, ran scripts nobody may have
# reviewed, even if the branch was merged later. GitHub is left out: the run's own record and
# main's commits are given. Here main was at A, and then at M, which merged a branch of two
# commits, X and then Y. Z is on a branch that isn't merged.
A, X, Y, M, Z = (c * 40 for c in "abcde")
HISTORY = {M: [A, Y], Y: [X], X: [A], A: []}


def read_run(sha=M, history=HISTORY, head=M, **info):
    """How the collector takes one run: "read", or "refused" and its message."""
    real_api, real_gh = sr.api, sr.gh
    record = {"path": sr.WORKFLOW, "event": "workflow_dispatch", "head_sha": sha,
              "run_attempt": 1, **info}
    listed = [{"sha": c, "parents": [{"sha": p} for p in ps]} for c, ps in history.items()]

    def fake_gh(*args):
        if args == ("api", f"repos/{sr.REPO}/branches/main"):
            return json.dumps({"commit": {"sha": head}}).encode("utf-8")
        for page in range(1, len(listed) // 100 + 2):
            if args == ("api", f"repos/{sr.REPO}/commits?sha={head}&per_page=100&page={page}"):
                return json.dumps(listed[100 * (page - 1):100 * page]).encode("utf-8")
        raise AssertionError(f"unexpected gh call: {args!r}")

    sr.api = lambda path: record if path == "runs/7" else {"jobs": []}
    sr.gh = fake_gh
    sr.main_line.cache_clear()
    try:
        sr.run_jobs("7")
        return "read", ""
    except SystemExit as e:
        return ("refused" if e.code else "exited 0"), str(e.code)
    finally:
        sr.api, sr.gh = real_api, real_gh
        sr.main_line.cache_clear()


check("a dispatched run of the shard workflow on main's latest commit is read",
      read_run()[0], "read")
check("one on an earlier commit main was at is read", read_run(A)[0], "read")
for sha, which in ((Y, "a merged branch's last commit"), (X, "a merged branch's earlier commit"),
                   (Z, "an unmerged branch's commit")):
    outcome, msg = read_run(sha)
    check(f"one on {which} is refused, naming the run and the commit",
          (outcome, "run 7" in msg and sha in msg), ("refused", True))
check("a pull request's run of the shard workflow is refused",
      read_run(event="pull_request")[0], "refused")
check("a dispatched run of another workflow is refused",
      read_run(path=".github/workflows/ci.yml")[0], "refused")
check("a run whose head_sha isn't a commit id is refused", read_run("main")[0], "refused")
LONG = {f"{i:040x}": [f"{i - 1:040x}"] if i else [] for i in range(150)}
check("main's line is read across pages of GitHub's list",
      read_run(f"{0:040x}", history=LONG, head=f"{149:040x}")[0], "read")
check("a list of main's commits that lacks one of its line stops it",
      read_run(history={M: [A, Y], Y: [X], X: [A]})[0], "refused")


def collect(jobs):
    """The collector end to end, with GitHub left out: one run, a job for each log. How it
    exited, and the file it wrote."""
    sr.run_jobs = lambda run: ("0" * 40, 1, [{"name": f"Shard s{i} (trusted)", "id": i,
                                             "attempt": 1, "conclusion": "success",
                                             "html_url": f"job {i}"} for i in jobs])
    sr.job_log = lambda i: jobs[i].encode("utf-8")
    sys.argv = ["shard_results.py", "1"]
    sys.stdout = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    status = 0
    try:
        sr.main()
    except SystemExit as e:
        status = e.code
    sys.stdout.flush()
    sys.stdout.seek(0)
    written, sys.stdout = json.load(sys.stdout), sys.__stdout__
    return status, written


# Two jobs' logs, one from before swap and one with it. Each attempt records the swap its own log
# gives, and one whose log gives none, none.
status, collected = collect({
    1: lines(H, "result: Old: outOfMemory in 5 s (cap 9 s), 1 MB free; y"),
    2: lines(H, "swap: 16G for each challenge's unit, none for the probes",
             "swap: New: allowance=16G swap_peak_mb=7",
             "result: New: accepted in 5 s (cap 9 s), swap 16G, 1 MB free; y")})
check("each attempt records the swap its own log gives, and only that",
      {c["name"]: {k: a[k] for a in c["attempts"] for k in ("swap", "swapMax") if k in a}
       for c in collected["challenges"]},
      {"Old": {}, "New": {"swap": "allowance=16G swap_peak_mb=7", "swapMax": "16G"}})
check("with no conflict, it exits 0", status, 0)
# An acceptance and a rejection of one challenge: the file is written, the conflict listed, and
# the collector exits non-zero, since each is a case for Marley.
status, collected = collect({1: lines(H, "result: Both: accepted in 5 s (cap 9 s)"),
                             2: lines(H, "result: Both: rejected in 5 s (cap 9 s)")})
check("a conflict is written and listed, and makes the collector exit non-zero",
      (collected["conflicts"], bool(status)), (["Both"], True))

print("test_shard_results.py: " + ("FAILED" if failed else "passed"))
sys.exit(1 if failed else 0)
