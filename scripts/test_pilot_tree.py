"""Tests of scripts/pilot_tree.py's verify, the check between the shard workflow's untrusted job
and its trusted one (guide/EXECUTABLE_GATE.md §4): a tar of a tree passes against that tree, and
one that differs from it in any way is refused, a path given twice among them. They need no
network and nothing of a release's. Run them with `python3 -B`, so that importing the script
leaves no bytecode.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pilot_tree  # noqa: E402

failed = False
MANIFEST = {"version": "1.1.0", "packages": [{"name": "mathlib", "rev": "0" * 40}]}


def check(label, got, want):
    global failed
    if got == want:
        print(f"ok: {label}")
    else:
        print(f"FAIL: {label}: expected {want!r}, got {got!r}")
        failed = True


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def verdict(members, extra=()):
    """What verify says of a download holding a tar of these (name, bytes) members, and of any
    extra files beside it: whether it refuses, and the lines it prints."""
    download = tempfile.mkdtemp(dir=tmp)
    with tarfile.open(os.path.join(download, pilot_tree.NAME), "w", format=tarfile.GNU_FORMAT) as t:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    for name in extra:
        write(os.path.join(download, name), b"x")
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            pilot_tree.verify(download, root)
        refused = False
    except SystemExit as e:
        refused = e.code == 1
    return refused, out.getvalue()


tmp = tempfile.mkdtemp()
try:
    # A release in miniature: two files, with a manifest as lake update leaves one.
    root = os.path.join(tmp, "release")
    files = {"lean/Foo.lean": b"theorem foo : True := trivial\n",
             "lean/lake-manifest.json": json.dumps(MANIFEST, indent=2).encode()}
    for name, data in files.items():
        write(os.path.join(root, *name.split("/")), data)
    same = sorted(files.items())

    refused, out = verdict(same)
    check("a tar of the tree itself passes", (refused, "ok:" in out), (False, True))
    refused, out = verdict([(n, d + b"-- changed\n" if n == "lean/Foo.lean" else d)
                            for n, d in same])
    check("a file that differs is refused",
          (refused, "differs from the pin: 'lean/Foo.lean'" in out), (True, True))
    refused, out = verdict([x for x in same if x[0] != "lean/Foo.lean"])
    check("a missing file is refused", (refused, "missing from the untrusted tree" in out),
          (True, True))
    refused, out = verdict(same + [("lean/Extra.lean", b"")])
    check("an extra file is refused", (refused, "not in the pin's tree: 'lean/Extra.lean'" in out),
          (True, True))
    for bad in ("../lean/Foo.lean", "/lean/Foo.lean", "lean/../Foo.lean", "other/Foo.lean"):
        refused, out = verdict(same + [(bad, b"")])
        check(f"an unsafe path, {bad}, is refused", (refused, f"unsafe path: {bad!r}" in out),
              (True, True))
    refused, out = verdict(same, extra=["other.tar"])
    check("a download holding anything beside the tar is refused", refused, True)

    reformatted = json.dumps(MANIFEST).encode()
    refused, out = verdict([(n, reformatted if n == "lean/lake-manifest.json" else d)
                            for n, d in same])
    check("a manifest lake update rewrote with the same contents passes, with a note",
          (refused, "same contents" in out), (False, True))
    changed = json.dumps({**MANIFEST, "packages": ["TAMPERED"]}).encode()
    refused, out = verdict([(n, changed if n == "lean/lake-manifest.json" else d)
                            for n, d in same])
    check("a manifest with other contents is refused",
          (refused, "differs from the pin: lean/lake-manifest.json" in out), (True, True))

    # Round 1's G12 and the red team's T8: with a path given twice, verify kept the last copy for
    # the byte comparison and read the first manifest, so a tampered copy of each passed.
    twice = [("lean/lake-manifest.json", reformatted), ("lean/lake-manifest.json", changed),
             ("lean/Foo.lean", b"tampered\n"), ("lean/Foo.lean", files["lean/Foo.lean"])]
    refused, out = verdict(twice)
    check("a path given twice is refused, whichever copy matches",
          (refused, "given twice: 'lean/lake-manifest.json'" in out,
           "given twice: 'lean/Foo.lean'" in out), (True, True, True))
    refused, out = verdict(same + [("lean/Foo.lean", files["lean/Foo.lean"])])
    check("a file given twice, both copies the same, is refused too",
          (refused, "given twice: 'lean/Foo.lean'" in out), (True, True))
finally:
    shutil.rmtree(tmp)

print("test_pilot_tree.py: " + ("FAILED" if failed else "passed"))
sys.exit(1 if failed else 0)
