#!/bin/sh
set -e
cd "$(dirname "$0")"
BUILD="${BUILD_DIR:-../../.work/host}"
cmake -S . -B "$BUILD" -DCMAKE_BUILD_TYPE=Debug >/dev/null
cmake --build "$BUILD"
"$BUILD/vtg_tests"
