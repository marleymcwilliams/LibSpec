#!/usr/bin/env bash
# Installs elan, Lean's toolchain manager, at a pinned release, and only if its download has the
# SHA-256 below: elan-init.sh would install whichever release is newest. elan then installs the
# Lean that lean/lean-toolchain names, the first time something needs it. The workflows run
# this, on Linux x86-64; on your own machine, install elan as REPRODUCE.md says.
#
# usage: bash scripts/install-elan.sh
set -euo pipefail

ELAN_VERSION=v4.5.0
ELAN_FILE=elan-x86_64-unknown-linux-gnu.tar.gz
# The SHA-256 of that release's $ELAN_FILE.
ELAN_SHA256=797beeb1244d07a6887942f85b32b5c03339c5a69adbb24ffa6ca747eb6bd5e4

t="$(mktemp -d)"
trap 'rm -rf "$t"' EXIT
curl -sSfL --retry 5 -o "$t/elan.tar.gz" \
  "https://github.com/leanprover/elan/releases/download/$ELAN_VERSION/$ELAN_FILE"
echo "$ELAN_SHA256  $t/elan.tar.gz" | sha256sum -c --quiet -
tar -xzf "$t/elan.tar.gz" -C "$t"
"$t/elan-init" -y --default-toolchain none
"$HOME/.elan/bin/elan" --version
