#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Takes the game from LinHT-utils again: upstream/ holds its files unchanged.
#
#   scripts/update-upstream.sh [ref]      a branch, tag or commit, default main
set -eu

ref=${1:-main}
repo=M17-Project/LinHT-utils
cd "$(dirname "$0")/.."

commit=$(git ls-remote "https://github.com/$repo.git" "$ref" | cut -f1 | head -n 1)
commit=${commit:-$ref}
raw="https://raw.githubusercontent.com/$repo/$commit"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

for f in racer.c racer.h racer_snd.c racer_snd.h render3d.h font6x12.h racer_assets.h racer_assets.bin assets/font6x12-OFL.txt assets/racer-title.png; do
    curl -fsSL -o "$tmp/$(basename "$f")" "$raw/linht-menu/$f"
done
curl -fsSL -o "$tmp/LICENSE" "$raw/LICENSE"

mv "$tmp/racer-title.png" web/assets/racer-title.png
mv "$tmp"/* upstream/
echo "$commit" > upstream/COMMIT
echo "upstream/ is now $repo at $commit. Build it again: make wasm, or docker compose build"
