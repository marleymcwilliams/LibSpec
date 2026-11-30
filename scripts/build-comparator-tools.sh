#!/usr/bin/env bash
# Builds Comparator's tools into <dest>/bin: comparator, lean4export and landrun, and with
# --with-nanoda also nanoda_bin, the nanoda kernel the full-strength run enables.
# comparator is pinned to its v4.34.0 tag, whose manifest pins lean4export v4.34.0.
# Both Lean tools are built with this repo's lean-toolchain: lean4export reads our
# .olean files, which load only under the exact Lean version that wrote them.
# landrun is built with the Go pinned below, which this script downloads and checks against
# its SHA-256, and nanoda with the Rust pinned below. The pins are in this file so that the
# tools' cache key, a hash of it, changes with them.
# Needs git, curl and elan, and rustup for nanoda. Linux on x86-64 only (landrun uses Landlock,
# and the Go download is for that platform).
set -euo pipefail

COMPARATOR_REV=d03acab154d269c06e60e4de7e4cc85deebff94b # tag v4.34.0, patched below
LANDRUN_REV=811cfff51ceaf3d9843708aa6d22e9b84ccac8b4    # main, 2026-10-13
NANODA_REV=d0a02cc5defadd683f62f9d078f41688314fa31f     # master, 2026-10-27 (0.4.30), patched below
GO_VERSION=1.27.4                                       # landrun's go.mod asks for 1.24.0 or later
# The SHA-256 of go$GO_VERSION.linux-amd64.tar.gz, as https://go.dev/dl/ lists it.
GO_SHA256=7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840
RUST_VERSION=1.100.1

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="${1:?usage: build-comparator-tools.sh <dest> [--with-nanoda]}"
with_nanoda="${2:-}"
src="$(mktemp -d)"
trap 'rm -rf "$src"' EXIT
mkdir -p "$dest/bin"

git clone -q https://github.com/leanprover/comparator "$src/comparator"
git -C "$src/comparator" checkout -q "$COMPARATOR_REV"
# Our one change to Comparator: its sandboxed `lake build` may see LEAN_NUM_THREADS. Landrun omits
# a variable that isn't set, so a run that doesn't set it is unchanged. It changes no check, only
# how many Lean processes a build runs at once (guide/EXECUTABLE_GATE.md §4). It's in this script
# so that the tools' cache key, a hash of this file, changes with it.
git -C "$src/comparator" apply - <<'PATCH'
--- a/Main.lean
+++ b/Main.lean
@@ -124,7 +124,7 @@
   runSandBoxed {
     cmd := "lake",
     args := #["build", target.toString],
-    envPass := #["PATH", "HOME", "LEAN_ABORT_ON_PANIC"]
+    envPass := #["PATH", "HOME", "LEAN_ABORT_ON_PANIC", "LEAN_NUM_THREADS"]
     envOverride := #[("LEAN_ABORT_ON_PANIC", some "1")]
     readablePaths := #[projectDir]
     writablePaths := #[dotLakeDir]
PATCH
git -C "$src/comparator" diff
cp "$root/lean/lean-toolchain" "$src/comparator/lean-toolchain"
(cd "$src/comparator" && lake build lean4export comparator)
cp "$src/comparator/.lake/build/bin/comparator" "$dest/bin/"
cp "$src/comparator/.lake/packages/lean4export/.lake/build/bin/lean4export" "$dest/bin/"

# Go, at the pinned version, and only if its download has the SHA-256 above. With
# GOTOOLCHAIN=local, go never fetches another version for landrun.
curl -sSfL --retry 5 -o "$src/go.tar.gz" "https://go.dev/dl/go$GO_VERSION.linux-amd64.tar.gz"
echo "$GO_SHA256  $src/go.tar.gz" | sha256sum -c --quiet -
tar -xzf "$src/go.tar.gz" -C "$src"
export GOROOT="$src/go" GOTOOLCHAIN=local PATH="$src/go/bin:$PATH"
go version

git clone -q https://github.com/Zouuup/landrun "$src/landrun"
git -C "$src/landrun" checkout -q "$LANDRUN_REV"
(cd "$src/landrun" && go build -o "$dest/bin/landrun" ./cmd/landrun)

if [ "$with_nanoda" = "--with-nanoda" ]; then
  git clone -q https://github.com/ammkrn/nanoda_lib "$src/nanoda"
  git -C "$src/nanoda" checkout -q "$NANODA_REV"
  # Our one change to nanoda: its checking threads' stack, from 16 MiB to 1 GiB. It changes no
  # check, only how deep the checker can recurse before it aborts (guide/EXECUTABLE_GATE.md §4).
  # It's in this script so that the tools' cache key, a hash of this file, changes with it.
  git -C "$src/nanoda" apply - <<'PATCH'
--- a/src/lib.rs
+++ b/src/lib.rs
@@ -20,4 +20,4 @@
 pub mod unique_hasher;
 pub mod util;

-pub(crate) const STACK_SIZE: usize = 16_777_216;
+pub(crate) const STACK_SIZE: usize = 1_073_741_824;
PATCH
  git -C "$src/nanoda" diff
  rustup toolchain install "$RUST_VERSION" --profile minimal
  (cd "$src/nanoda" && cargo "+$RUST_VERSION" build --release --locked)
  cp "$src/nanoda/target/release/nanoda_bin" "$dest/bin/"
elif [ -n "$with_nanoda" ]; then
  echo "unknown option: $with_nanoda" >&2
  exit 2
fi

ls -l "$dest/bin"
