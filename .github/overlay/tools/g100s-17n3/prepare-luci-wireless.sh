#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Patch LuCI wireless overview in the build checkout to support radio-only editing
# (wifi-device modal without mutating MLO wifi-iface sections) and per-band width guards.
# A changed upstream feed needs review; refuse to overwrite unexpected content.
set -eu
repo="$(cd "$(dirname "$0")/../.." && pwd)"
patchfile="$repo/tools/g100s-17n3/luci-wireless-radio-edit.patch"
target="${1:-$repo/feeds/luci/modules/luci-mod-network/htdocs/luci-static/resources/view/network/wireless.js}"

upstream_sha=f52bb32428ca12ed7268498143b64518d91c42709c940040166f9527a3174f57
patched_sha=700e90c01c3186c7cbaa74b37f5e05c0ccb8e72a1984d41492a4506048041edc

hash_file() {
	if command -v sha256sum >/dev/null 2>&1; then
		sha256sum "$1" | awk '{print $1}'
	else
		shasum -a 256 "$1" | awk '{print $1}'
	fi
}

test -f "$patchfile" && test ! -L "$patchfile" || { echo 'Missing wireless radio-edit patch.' >&2; exit 1; }
test -f "$target" && test ! -L "$target" || { echo 'Install luci feed first (wireless.js missing or symlink).' >&2; exit 1; }

cur_sha="$(hash_file "$target")"
if [ "$cur_sha" = "$patched_sha" ]; then
	exit 0
fi
if [ "$cur_sha" != "$upstream_sha" ]; then
	echo "Unexpected upstream wireless.js ($cur_sha), refusing to patch." >&2
	exit 1
fi

tmpd="$(mktemp -d "${target%/*}/.wireless.patch.XXXXXX")"
trap 'rm -rf "$tmpd"' EXIT
cp "$target" "$tmpd/wireless.js"
patch -F 0 -s "$tmpd/wireless.js" < "$patchfile"

new_sha="$(hash_file "$tmpd/wireless.js")"
if [ "$new_sha" != "$patched_sha" ]; then
	echo "Patched wireless.js checksum mismatch ($new_sha != $patched_sha)." >&2
	exit 1
fi
chmod 0644 "$tmpd/wireless.js"
mv -f "$tmpd/wireless.js" "$target"