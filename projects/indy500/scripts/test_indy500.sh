#!/usr/bin/env bash
# Run the comparison tests of indy500/tests (Unicorn): all of them, in parallel.
#   scripts/test_indy500.sh [--quick] [test_name ...]
# --quick: 20 cases per test (enough to see that something broke); without it each test runs its own default number of cases.
# Prints one line per test and a summary; the exit status is the number of tests that failed (0 if all passed).
set -u
cd "$(dirname "$0")/.."
python3 scripts/check_layers.py || exit 1          # the packages depend on each other only in the allowed direction, and no module binds a constant twice
cases=()
if [[ ${1:-} == --quick ]]; then cases=(20); shift; fi
if [[ $# -gt 0 ]]; then tests=("$@"); else tests=($(ls indy500/tests/test_*.py | xargs -n1 basename | sed 's/\.py$//')); fi
run() {
  name=$1; shift
  out=$(PYTHONPATH=. timeout 1800 uv run --python 3.13 --with unicorn==2.1.4 --with numpy python -m "indy500.tests.$name" "$@" 2>&1)
  status=$?
  if [[ $status -eq 0 ]]; then echo "PASS $name: $(echo "$out" | tail -n 1 | cut -c1-110)"; else echo "FAIL $name: $(echo "$out" | tail -n 3 | tr '\n' ' ' | cut -c1-200)"; fi
}
export -f run
printf '%s\n' "${tests[@]}" | xargs -P "${JOBS:-4}" -I{} bash -c "run {} ${cases[*]:-}" | sort | tee "${TMPDIR:-/tmp}/indy500_tests.txt"
failed=$(grep -c '^FAIL' "${TMPDIR:-/tmp}/indy500_tests.txt")
echo "$(grep -c '^PASS' "${TMPDIR:-/tmp}/indy500_tests.txt") passed, $failed failed"
exit "$failed"
