#!/bin/sh
# Prepare the files of Indianapolis 500 for the rebuilt logic: copy what it reads from a folder
# that holds the original files, and unpack the executable (EXEPACK) with deark.
#
# Usage: projects/indy500/scripts/prepare_indy500.sh FOLDER_WITH_THE_ORIGINAL_FILES
# Needs deark (https://entropymine.com/deark/), on the PATH or built in tools/deark/deark.
# Nothing is written outside work/indy500 (ignored by Git).
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)        # the root of dos-re: work/ and tools/ are shared by the projects
SOURCE=${1:?usage: prepare_indy500.sh FOLDER_WITH_THE_ORIGINAL_FILES}
RUN=$ROOT/work/indy500/run
TEMP=$ROOT/work/indy500/unpacked
DEARK=$(command -v deark || echo "$ROOT/tools/deark/deark")
[ -x "$DEARK" ] || { echo "deark not found: install it or build tools/deark"; exit 1; }
mkdir -p "$RUN" "$TEMP"
for name in INDY.EXE INDY.1 INDY.2 DEFSET.1 DEFSET.2 DEFSET.3; do
    [ -f "$SOURCE/$name" ] || { echo "missing $SOURCE/$name"; exit 1; }
done
cp "$SOURCE"/INDY.1 "$SOURCE"/INDY.2 "$SOURCE"/DEFSET.[123] "$RUN"/
for name in SETTING.1 SETTING.2 SETTING.3; do [ -f "$SOURCE/$name" ] && cp "$SOURCE/$name" "$RUN"/; done
rm -f "$TEMP"/output.*.exe
"$DEARK" -m exepack -o "$TEMP/output" "$SOURCE/INDY.EXE" >/dev/null 2>&1
cp "$TEMP/output.000.exe" "$RUN/INDYU.EXE"
echo "original INDY.EXE   $(sha256sum "$SOURCE/INDY.EXE" | cut -c1-16)  (expected 8f068e0a31cbccb5)"
echo "unpacked INDYU.EXE  $(sha256sum "$RUN/INDYU.EXE" | cut -c1-16)  (expected 0e91361eb580b13b)"
echo "files ready in $RUN"
