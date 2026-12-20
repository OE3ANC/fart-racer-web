#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Takes three.js (MIT) into web/vendor/, so that the page asks no other server
# for anything. The bare import "three" of the loaders becomes a path.
#
#   scripts/fetch-three.sh [version]
set -eu

v=${1:-0.187.0}
cd "$(dirname "$0")/.."
d=web/vendor
base="https://cdn.jsdelivr.net/npm/three@$v"
mkdir -p "$d"

curl -fsSL -o "$d/three.module.min.js" "$base/build/three.module.min.js"
curl -fsSL -o "$d/three.core.min.js" "$base/build/three.core.min.js"
curl -fsSL -o "$d/GLTFLoader.js" "$base/examples/jsm/loaders/GLTFLoader.js"
curl -fsSL -o "$d/BufferGeometryUtils.js" "$base/examples/jsm/utils/BufferGeometryUtils.js"
curl -fsSL -o "$d/SkeletonUtils.js" "$base/examples/jsm/utils/SkeletonUtils.js"
curl -fsSL -o "$d/RoomEnvironment.js" "$base/examples/jsm/environments/RoomEnvironment.js"
curl -fsSL -o "$d/LICENSE-three.txt" "$base/LICENSE"

sed -i -e "s#from 'three'#from './three.module.min.js'#" -e "s#'../utils/\([A-Za-z]*\).js'#'./\1.js'#" \
    "$d/GLTFLoader.js" "$d/BufferGeometryUtils.js" "$d/SkeletonUtils.js" "$d/RoomEnvironment.js"
# the small build asks for the large core: it gets the small one
sed -i -e 's#\./three\.core\.js#./three.core.min.js#g' "$d/three.module.min.js"
echo "$v" > "$d/VERSION"
echo "three.js $v is in $d"
