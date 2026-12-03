"""Helpers for scripts/pilot-shard.sh, the trusted job's Comparator runs (guide/EXECUTABLE_GATE.md
§4). The release's files are read as data, and anything of the release's that this prints is
printed with repr, so it can't pass for a result line or a GitHub workflow command.

usage: python3 scripts/pilot_shard.py challenges PLAN SHARD
       python3 scripts/pilot_shard.py config RELEASE_LEAN_DIR CHALLENGE OUT.json
       python3 scripts/pilot_shard.py leanpath RELEASE_LEAN_DIR TRUSTED_DIR TOOLCHAIN_LIB
       python3 scripts/pilot_shard.py resolution TRUSTED_DIR TOOLCHAIN_LIB RESOLVER
       python3 scripts/pilot_shard.py classify VERDICT CONFIG EXIT_FILE ELAPSED CAP FULL_CAP FIRST UNIT_FILE
       python3 scripts/pilot_shard.py unit UNIT_FILE
       python3 scripts/pilot_shard.py swap-line UNIT_FILE SWAP_MAX
       python3 scripts/pilot_shard.py unit-out-of-memory UNIT_FILE
       python3 scripts/pilot_shard.py sample CGROUP_FILE OUT SECONDS THREADS
       python3 scripts/pilot_shard.py sample-line OUT
       python3 scripts/pilot_shard.py results RESULTS.tsv SHARD OUT.json [SWAP_MAX]

A shard is a name from pilot/data/shard-plan.json, or solo-<Challenge> for one challenge rerun in
a job of its own. A result is one of:
- accepted: Comparator exited 0, and its verdict says both kernels accepted;
- rejected: Comparator exited 1, and its verdict says it rejected the solution: a mismatched
  statement or constant, a disallowed axiom, or the refusal of Lean's kernel;
- kernelsDisagree: nanoda failed while Lean's kernel accepted, and nanoda wasn't killed by
  SIGKILL. It stays unknown, and is flagged;
- outOfMemory: the memory limit stopped it. systemd's result for its unit is oom-kill, or the
  kernel counted an OOM kill in the unit's cgroup. It stays unknown;
- buildError: anything else that stopped it, such as a failed build or export, a crash, a kill
  by a signal, nanoda's included, Lean's kernel running out of a resource, or no verdict to grade;
- tooLarge: it timed out as the first challenge in its job, or with the full cap, 5 hours unless
  the run raised it ("too large to check yet", at the capSeconds its result records);
- cutOff: it timed out with less than the full cap, after other challenges in its job, so it
  gets one rerun in a job of its own;
- notStarted: its job ran out of time before it began, so it gets a rerun too.
Only a rejection is evidence that fails. Running out of memory, build errors and timeouts stay
unknown. How each unit ended comes from scripts/pilot-unit-end.sh, in systemd's and the kernel's
words, never the release's.

Comparator's verdict is a JSON file it writes outside the sandbox, once its sandboxed children have
exited (the patch in scripts/build-comparator-tools.sh). The release's builds print into
Comparator's log, so the log is never read: a result comes from the verdict, the exit status the
shell around Comparator records, and systemd's record of the unit. A verdict counts only if it
names the config's modules and its fields hold together.

The sampler watches a running unit from outside the sandbox, through its cgroup. A process in the
unit can rename itself, so it could distort the counts, but all that's ever printed is numbers.

nanoda reports a refusal by panicking, as it does an internal error, so its exit code can't
tell the two apart, and a refusal counts only when Lean's kernel refuses too. Exit 137 is
128 + SIGKILL, as Lean's wait reports a signal. With no OOM kill in the unit, that's a build
error. So is Lean's kernel running out of stack or memory, which refuses nothing.
"""
import json
import os
import re
import sys
import time

NAME = re.compile(r"^[A-Za-z0-9_]+$")
SHARD = re.compile(r"^[A-Za-z0-9_-]+$")
KEEP = ("challenge_module", "solution_module", "theorem_names", "definition_names",
        "permitted_axioms")
# Comparator's verdict, as the patch in scripts/build-comparator-tools.sh writes it.
VERDICT_KEYS = {"version", "challenge_module", "solution_module", "outcome", "stage",
                "lean_kernel", "external_kernels"}
BUILD_STAGES = ("build_challenge", "export_challenge", "build_solution", "export_solution", "parse")
REJECTED_AT = {"compare": "a mismatched statement or constant", "axioms": "a disallowed axiom",
               "kernels": "Lean's kernel refused the solution"}
CORE = ("Init", "Std", "Lean", "Lake")
UNIT_END = re.compile(r"result=(\S+) code=(\S+) status=(\S+) peak_bytes=(\d+|-) oom_kills=(\d+|-)"
                      r" swap_peak_bytes=(\d+|-)")
# A swap allowance as scripts/pilot-shard.sh takes it: 0, or a size in M or G, as systemd reads it.
SWAP_MAX = re.compile(r"^(0|[1-9][0-9]*[MG])$")


def challenges(plan, shard):
    if not SHARD.match(shard):
        sys.exit(f"FAIL: not a shard name: {shard!r}")
    p = json.load(open(plan, encoding="utf-8"))
    if shard.startswith("solo-"):
        name = shard[len("solo-"):]
        if not NAME.match(name) or not any(name in s["challenges"] for s in p["shards"].values()):
            sys.exit(f"FAIL: {name!r} is in no shard of the plan")
        return [name]
    if shard not in p["shards"]:
        sys.exit(f"FAIL: no shard {shard!r} in the plan")
    return p["shards"][shard]["challenges"]


def config(lean_dir, name, out):
    if not NAME.match(name):
        sys.exit(f"FAIL: not a challenge name: {name!r}")
    src = json.load(open(os.path.join(lean_dir, "ComparatorChallenges", name + ".json"),
                         encoding="utf-8"))
    cfg = {k: src[k] for k in KEEP if k in src}
    for k in ("challenge_module", "solution_module"):
        if not isinstance(cfg.get(k), str) or not re.match(r"^[A-Za-z0-9_.]+$", cfg[k]):
            sys.exit(f"FAIL: {name}: {k} isn't a module name")
    # Comparator accepts a config that names no theorem having checked nothing, so its
    # acceptance would mean nothing. It compares a definition the config names by its type, not
    # its body, which the solution gives, so the log names each one. pilot/collect.py refuses
    # the same configs, and records those definitions as the challenge's openDefinitions.
    names = cfg.get("theorem_names")
    if not (isinstance(names, list) and names and all(isinstance(n, str) and n for n in names)):
        sys.exit(f"FAIL: {name}: theorem_names is {names!r}, which names no theorem")
    defs = cfg.get("definition_names", [])
    if not (isinstance(defs, list) and all(isinstance(n, str) and n for n in defs)):
        sys.exit(f"FAIL: {name}: definition_names is {defs!r}, which isn't a list of names")
    # Full strength, whatever the release's config says. Anything not in KEEP, such as an
    # external kernel's command, is dropped.
    cfg["enable_nanoda"] = True
    json.dump(cfg, open(out, "w", encoding="utf-8"), indent=2)
    print("theorems:", repr(cfg.get("theorem_names", [])), file=sys.stderr)
    print("definitions the solution gives:", repr(defs), file=sys.stderr)
    print("permitted axioms:", repr(cfg.get("permitted_axioms", [])), file=sys.stderr)
    print(cfg["solution_module"])  # checked against the pattern above


def leanpath(lean_dir, trusted, toolchain_lib):
    """The exports' LEAN_PATH, which stands in for `lake env`, so that the release's lakefile isn't
    run outside the sandbox. Lean resolves a module through the first entry that holds its
    top-level directory, and lean4export appends the toolchain's library after LEAN_PATH. So the
    path starts with the trusted copies: the toolchain's library, then each frozen package's
    outputs through its read-only mount outside .lake. Only then come the release's own outputs
    and the other packages', which a build in the sandbox can write."""
    mounted = sorted(os.listdir(trusted)) if os.path.isdir(trusted) else []
    dirs = [toolchain_lib] + [os.path.join(trusted, p, "lib", "lean") for p in mounted]
    dirs.append(os.path.join(lean_dir, ".lake", "build", "lib", "lean"))
    pkgs = os.path.join(lean_dir, ".lake", "packages")
    for p in sorted(os.listdir(pkgs)):
        if p not in mounted:
            dirs.append(os.path.join(pkgs, p, ".lake", "build", "lib", "lean"))
    print(":".join(dirs))


def roots(base):
    """A module for each top-level root under base: the root module itself where it has one,
    otherwise the first module under its directory."""
    out = {}
    for e in sorted(os.listdir(base)):
        full = os.path.join(base, e)
        if e.endswith(".olean") and os.path.isfile(full):
            out.setdefault(e[:-len(".olean")], e[:-len(".olean")])
        elif os.path.isdir(full):
            for d, dirs, files in sorted(os.walk(full)):
                dirs.sort()
                ol = sorted(f for f in files if f.endswith(".olean"))
                if ol:
                    rel = os.path.relpath(os.path.join(d, ol[0]), base)[:-len(".olean")]
                    out.setdefault(e, rel.replace(os.sep, "."))
                    break
    return out


def resolution(trusted, toolchain_lib, resolver):
    """Checks, with Lean's own resolution, that every root of the trusted packages resolves into
    its read-only mount, and Lean's core into the toolchain. Exits 1 otherwise."""
    import subprocess
    want = {}
    for root, mod in roots(toolchain_lib).items():
        if root in CORE:
            want[mod] = toolchain_lib
    for p in sorted(os.listdir(trusted)):
        base = os.path.join(trusted, p, "lib", "lean")
        if os.path.isdir(base):
            for mod in roots(base).values():
                want.setdefault(mod, base)
    r = subprocess.run(["lean", "--run", resolver] + sorted(want), capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"FAIL: the resolver failed: {r.stderr.strip()!r}")
    got = dict(l.split(" ", 2)[1:] for l in r.stdout.splitlines() if l.startswith("resolves: "))
    bad = [m for m in want if not got.get(m, "").startswith(want[m] + os.sep)]
    if bad:
        for m in bad:
            print(f"FAIL: {m} resolves to {got.get(m)!r}, not under {want[m]}")
        sys.exit(1)
    print(f"ok: the exports resolve all {len(want)} trusted roots to the trusted copies, "
          f"Mathlib and Init among them" if any(m.startswith("Mathlib") for m in want) else
          f"ok: the exports resolve all {len(want)} trusted roots to the trusted copies")


def unit_end(path):
    """How a challenge's unit ended, as scripts/pilot-unit-end.sh recorded it, or None if it
    didn't: the unit's file is written outside the sandbox, by that script alone."""
    if not os.path.exists(path):
        return None
    m = UNIT_END.fullmatch(open(path, encoding="utf-8", errors="replace").read().strip())
    if not m:
        return None
    result, code, status, peak, kills, swap = m.groups()
    mb = lambda b: b if b == "-" else str(int(b) // (1024 * 1024))
    return {"result": result, "code": code, "status": status, "peak_mb": mb(peak),
            "oom_kills": kills, "swap_peak_mb": mb(swap)}


def unit_line(path):
    """The part of a challenge's "unit:" line after its name."""
    end = unit_end(path)
    if end is None:
        return "not recorded"
    return " ".join(f"{k}={end[k]}" for k in ("result", "code", "status", "peak_mb", "oom_kills"))


def swap_line(path, allowance):
    """The part of a challenge's "swap:" line after its name: the swap its unit was allowed, and
    the most of its memory that was in swap at once."""
    if not SWAP_MAX.match(allowance):
        sys.exit(f"not a swap allowance: {allowance!r}")
    end = unit_end(path)
    return f"allowance={allowance} swap_peak_mb={end['swap_peak_mb'] if end else '-'}"


def out_of_memory(end):
    """Whether the memory limit stopped a unit: systemd says so, or the kernel counted a kill."""
    return end is not None and (end["result"] == "oom-kill" or end["oom_kills"] not in ("-", "0"))


SAMPLE = re.compile(r"^threads=(?:default|\d+) lean_max=\d+ lean_anon_mb=\d+ lean_rss_mb=\d+ "
                    r"nanoda_anon_mb=\d+ unit_anon_mb=\d+ samples=\d+$")


def status_kb(pid, field):
    """A field of /proc/PID/status, in kB, or 0 if the process has gone."""
    try:
        with open(f"/proc/{pid}/status", encoding="ascii", errors="replace") as f:
            for line in f:
                if line.startswith(field + ":"):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return 0


def comm(pid):
    try:
        with open(f"/proc/{pid}/comm", encoding="ascii", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def sample(cgroup_file, out, seconds, threads):
    """Until it's stopped, records the most each counter reached while the unit in CGROUP_FILE
    ran. It rewrites OUT after each look, so a unit that's killed leaves what was seen last."""
    most = {"lean_max": 0, "lean_anon_mb": 0, "lean_rss_mb": 0, "nanoda_anon_mb": 0,
            "unit_anon_mb": 0}
    samples = 0
    while True:
        time.sleep(float(seconds))
        try:
            with open(cgroup_file, encoding="ascii") as f:
                cgroup = "/sys/fs/cgroup" + f.read().strip()
            with open(f"{cgroup}/cgroup.procs", encoding="ascii") as f:
                pids = f.read().split()
            with open(f"{cgroup}/memory.stat", encoding="ascii") as f:
                unit_anon = next(int(l.split()[1]) for l in f if l.startswith("anon "))
        except (OSError, ValueError, StopIteration):
            continue
        names = {pid: comm(pid) for pid in pids}
        lean = [pid for pid, name in names.items() if name == "lean"]
        nanoda = [pid for pid, name in names.items() if name == "nanoda_bin"]
        most["lean_max"] = max(most["lean_max"], len(lean))
        most["lean_anon_mb"] = max([most["lean_anon_mb"]] + [status_kb(p, "RssAnon") // 1024 for p in lean])
        most["lean_rss_mb"] = max([most["lean_rss_mb"]] + [status_kb(p, "VmRSS") // 1024 for p in lean])
        most["nanoda_anon_mb"] = max([most["nanoda_anon_mb"]] + [status_kb(p, "RssAnon") // 1024 for p in nanoda])
        most["unit_anon_mb"] = max(most["unit_anon_mb"], unit_anon // (1024 * 1024))
        samples += 1
        counters = " ".join(f"{k}={v}" for k, v in most.items())
        with open(out + ".tmp", "w", encoding="ascii") as f:
            f.write(f"threads={threads} {counters} samples={samples}\n")
        os.replace(out + ".tmp", out)


def sample_line(path):
    try:
        with open(path, encoding="ascii") as f:
            line = f.read().strip()
    except (OSError, UnicodeDecodeError):
        return "not recorded"
    return line if SAMPLE.match(line) else "not recorded"


def kernel_run_ok(k):
    """Whether an external kernel's run in a verdict is in the patch's form: accepted with exit 0,
    exited with another code, or an error with none."""
    if not isinstance(k, dict) or not isinstance(k.get("name"), str):
        return False
    if k.get("status") == "error":
        return set(k) == {"name", "status"}
    code = k.get("exit_code")
    return (set(k) == {"name", "status", "exit_code"} and k["status"] in ("accepted", "exited")
            and type(code) is int and (code == 0) == (k["status"] == "accepted"))


def kernels_outcome(lean, kernels):
    """Comparator's outcome once the kernels have run, by the patch's rule. Only Lean's kernel can
    refuse; nanoda failing alone is a disagreement, and a run of it that was killed or couldn't
    start refused nothing, nor did Lean's kernel running out of a resource."""
    if lean == "rejected":
        return "rejected"
    if lean == "resource":
        return "kernel_error"
    if all(k["status"] == "accepted" for k in kernels):
        return "accepted"
    if any(k["status"] == "error" or k["exit_code"] == 137 for k in kernels):
        return "kernel_error"
    return "kernels_disagree"


def verdict(path, config):
    """(Comparator's verdict, None), or (None, why there's none to grade). Nothing the release
    builds can write the file, but it counts only if it's for this challenge's modules, with
    nanoda run, as every pilot config enables it, and its fields hold together."""
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
    except FileNotFoundError:
        return None, "left no verdict"
    except (OSError, ValueError):
        return None, "left a verdict that isn't JSON"
    cfg = json.load(open(config, encoding="utf-8"))
    if not (isinstance(v, dict) and set(v) == VERDICT_KEYS and type(v["version"]) is int
            and v["version"] == 1):
        return None, "left a verdict in a form this script doesn't know"
    modules = [cfg["challenge_module"], cfg["solution_module"]]
    if [v["challenge_module"], v["solution_module"]] != modules:
        return None, "left a verdict for other modules"
    kernels, stage, lean = v["external_kernels"], v["stage"], v["lean_kernel"]
    if not (isinstance(kernels, list) and all(kernel_run_ok(k) for k in kernels)):
        return None, "left a verdict with kernel runs this script doesn't know"
    if stage in BUILD_STAGES:
        ok = v["outcome"] == "build_error" and lean == "not_run" and not kernels
    elif stage in ("compare", "axioms"):
        ok = v["outcome"] == "rejected" and lean == "not_run" and not kernels
    elif stage in ("kernels", "complete"):
        ok = (lean in ("accepted", "rejected", "resource")
              and [k["name"] for k in kernels] == ["nanoda"]
              and v["outcome"] == kernels_outcome(lean, kernels)
              and (stage == "complete") == (v["outcome"] == "accepted"))
    else:
        ok = False
    if not ok:
        return None, "left a verdict whose fields don't hold together"
    return v, None


def verdict_words(v):
    """A checked verdict's fields, for a result's detail: fixed words, and nanoda's exit code."""
    runs = "".join(f", {k['name']} {k['status']}"
                   + (f" {k['exit_code']}" if k["status"] == "exited" else "")
                   for k in v["external_kernels"])
    return f"verdict {v['outcome']} at {v['stage']}, Lean's kernel {v['lean_kernel']}{runs}"


def classify(verdict_file, config, exit_file, elapsed, cap, full_cap, first, unit_file):
    """(status, detail). The detail is LibSpec's own words, the verdict's fixed ones, systemd's
    and the kernel's, never the release's. A unit the memory limit stopped is outOfMemory unless
    Comparator had already finished and accepted: both kernels' acceptance stands, and nothing
    else can be evidence once the kernel has killed part of the run."""
    elapsed, cap, full_cap, first = int(elapsed), int(cap), int(full_cap), first == "1"
    code = None
    if os.path.exists(exit_file):
        raw = open(exit_file).read().strip()
        code = int(raw) if re.fullmatch(r"-?\d+", raw) else None
    v, missing = verdict(verdict_file, config)
    basis = f"{verdict_words(v)}; exit {code}" if v else ""
    if code == 0 and v and v["outcome"] == "accepted":
        return "accepted", f"Lean's kernel and nanoda accepted ({basis})"
    end = unit_end(unit_file)
    if out_of_memory(end):
        return "outOfMemory", f"the memory limit stopped its unit: {unit_line(unit_file)}"
    # systemd says whether the time limit stopped the unit. With no record, the time it took does.
    timed_out = end["result"] == "timeout" if end else code is None and elapsed >= cap - 15
    if timed_out:
        if first or cap >= full_cap:
            return "tooLarge", f"timed out at {cap} s" + (", first in its job" if first else "")
        return "cutOff", f"timed out at {cap} s, less than the full {full_cap} s"
    if code is None:
        # The wrapper's unit stopped before the shell around Comparator could record its exit.
        return "buildError", f"the wrapper's unit stopped early: {unit_line(unit_file)}"
    if code not in (0, 1):
        return "buildError", f"Comparator exited with {code}, a crash or a signal"
    if v is None:
        return "buildError", f"Comparator exited with {code}, and {missing}"
    if code == 0 or v["outcome"] == "accepted":
        return "buildError", f"Comparator's exit and its verdict disagree ({basis})"
    if v["outcome"] == "rejected":
        return "rejected", f"{REJECTED_AT[v['stage']]} ({basis})"
    if v["outcome"] == "kernels_disagree":
        ret = next(k["exit_code"] for k in v["external_kernels"] if k["status"] == "exited")
        return "kernelsDisagree", f"nanoda exited with {ret} while Lean's kernel accepted ({basis})"
    if v["outcome"] == "kernel_error":
        if v["lean_kernel"] == "resource":
            return "buildError", f"Lean's kernel ran out of a resource, which refuses nothing ({basis})"
        if any(k["status"] == "error" for k in v["external_kernels"]):
            return "buildError", f"nanoda couldn't be run ({basis})"
        return "buildError", f"nanoda was killed by SIGKILL, with no OOM kill in its unit ({basis})"
    if v["stage"] == "parse":
        return "buildError", f"Comparator couldn't read an export ({basis})"
    return "buildError", f"a sandboxed build or export failed ({basis})"


def results(tsv, shard, out, swap_max="0"):
    """results.json for a shard. swapMax is the swap each challenge's unit was allowed, the same
    for the whole job, so that a result under swap can't be read as one without."""
    if not SWAP_MAX.match(swap_max):
        sys.exit(f"not a swap allowance: {swap_max!r}")
    rows = [l.rstrip("\n").split("\t") for l in open(tsv, encoding="utf-8") if l.strip()]
    doc = {
        "shard": shard,
        "commit": "7ef5c0cc5ca4b0e072b7a050fca09ab24bc6fa3a",
        "run": os.environ.get("GITHUB_RUN_ID"),
        "runAttempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "challenges": [{"name": n, "status": s, "seconds": int(t), "capSeconds": int(c),
                        "swapMax": swap_max, "freeMBAfter": int(f), "detail": d}
                       for n, s, t, c, f, d in rows],
    }
    json.dump(doc, open(out, "w", encoding="utf-8"), indent=2)


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "challenges":
        print("\n".join(challenges(*args)))
    elif cmd == "config":
        config(*args)
    elif cmd == "leanpath":
        leanpath(*args)
    elif cmd == "resolution":
        resolution(*args)
    elif cmd == "classify":
        print("\t".join(classify(*args)))
    elif cmd == "unit":
        print(unit_line(*args))
    elif cmd == "swap-line":
        print(swap_line(*args))
    elif cmd == "unit-out-of-memory":
        sys.exit(0 if out_of_memory(unit_end(*args)) else 1)
    elif cmd == "sample":
        sample(*args)
    elif cmd == "sample-line":
        print(sample_line(*args))
    elif cmd == "results":
        results(*args)
    else:
        sys.exit(f"usage: {sys.argv[0]} challenges|config|leanpath|resolution|classify|unit|swap-line|"
                 "sample|sample-line|unit-out-of-memory|results ...")


if __name__ == "__main__":
    main()
