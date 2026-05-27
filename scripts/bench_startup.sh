#!/usr/bin/env bash
# bench_startup.sh — Measure AgentStack CLI cold-start time.
#
# Runs each headless CLI subcommand 5 times and prints the average
# wall-clock time (in milliseconds). Designed to surface regressions in
# import-time work — the subcommands chosen here (`version`, `status`)
# should NOT touch MLX, ChromaDB, sentence-transformers, or any other
# heavy dependency once placeholder mode kicks in.
#
# Usage:
#   bash scripts/bench_startup.sh
#   bash scripts/bench_startup.sh --runs 10
#   bash scripts/bench_startup.sh --python python3.11
#
# Cross-platform notes:
#   * Linux / macOS: run directly (`./scripts/bench_startup.sh` after
#     `chmod +x`). Uses /usr/bin/time if available for higher precision;
#     otherwise falls back to bash's built-in `time` + EPOCHREALTIME.
#   * Windows: run under Git Bash, WSL, or MSYS2 — plain `cmd.exe`
#     won't parse this file. PowerShell users can run the equivalent
#     one-liner shown at the bottom of this script.
#   * No external benchmarking deps — pure bash + stdlib Python.

set -euo pipefail

RUNS=5
PYTHON_BIN="${PYTHON:-python}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --runs)
      RUNS="$2"
      shift 2
      ;;
    --python)
      PYTHON_BIN="$2"
      shift 2
      ;;
    -h|--help)
      grep '^#' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "unknown arg: $1" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Make sure the project root is importable when invoked from anywhere.
export PYTHONPATH="$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}"
# Avoid writing stale .pyc files mid-benchmark; they only matter on the
# first run, and we want every run to be representative of cold start.
export PYTHONDONTWRITEBYTECODE=1

# ─── timing helper ──────────────────────────────────────────────────
# Prints elapsed milliseconds for `$@` to stdout, swallows the command's
# own stdout/stderr so the timing line stays parseable.
_time_ms() {
  # EPOCHREALTIME (bash >= 5.0) gives microsecond precision portably.
  # If unavailable, fall back to `date +%s.%N` (GNU) or `python -c`.
  local start end
  if [[ -n "${EPOCHREALTIME:-}" ]]; then
    start="$EPOCHREALTIME"
    "$@" >/dev/null 2>&1 || true
    end="$EPOCHREALTIME"
  elif date +%s.%N >/dev/null 2>&1 && [[ "$(date +%N)" != "N" ]]; then
    start="$(date +%s.%N)"
    "$@" >/dev/null 2>&1 || true
    end="$(date +%s.%N)"
  else
    # Last-resort portable timer via Python (still stdlib only).
    "$PYTHON_BIN" - "$@" <<'PY'
import subprocess, sys, time
cmd = sys.argv[1:]
t0 = time.perf_counter()
subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(f"{(time.perf_counter() - t0) * 1000:.3f}")
PY
    return 0
  fi
  awk -v s="$start" -v e="$end" 'BEGIN { printf "%.3f\n", (e - s) * 1000 }'
}

# ─── benchmarks ─────────────────────────────────────────────────────
# Parallel arrays: BENCH_LABELS[i] describes BENCH_ARGS[i], which is a
# tab-separated string of args to pass to `$PYTHON_BIN`. We invoke via
# `python -c "..."` so the timing includes interpreter startup + import
# + arg parsing — i.e. exactly what a user pays at cold start.
declare -a BENCH_LABELS=(
  "agentstack-cli version"
  "agentstack-cli version --json"
  "agentstack-cli status"
  "agentstack-cli status --json"
  "import src.cli (no subcommand)"
)
# Use tab as the separator inside each entry — none of our args contain
# tabs, so this is unambiguous and avoids the shell-quoting trap that
# pipe-separated lists fall into when args have spaces.
TAB=$'\t'
declare -a BENCH_ARGS=(
  "-c${TAB}from src.cli import main; main()${TAB}version"
  "-c${TAB}from src.cli import main; main()${TAB}version${TAB}--json"
  "-c${TAB}from src.cli import main; main()${TAB}status"
  "-c${TAB}from src.cli import main; main()${TAB}status${TAB}--json"
  "-c${TAB}import src.cli"
)

printf "AgentStack CLI startup benchmark\n"
printf "  python  : %s (%s)\n" "$PYTHON_BIN" "$("$PYTHON_BIN" -c 'import sys; print(sys.version.split()[0])')"
printf "  runs    : %d per command\n" "$RUNS"
printf "  repo    : %s\n\n" "$REPO_ROOT"

printf "%-38s  %10s  %10s  %10s\n" "command" "min(ms)" "avg(ms)" "max(ms)"
printf "%-38s  %10s  %10s  %10s\n" "--------------------------------------" "----------" "----------" "----------"

for idx in "${!BENCH_LABELS[@]}"; do
  label="${BENCH_LABELS[$idx]}"
  # Split the tab-separated arg list back into an array.
  IFS=$'\t' read -ra py_args <<<"${BENCH_ARGS[$idx]}"
  cmd=("$PYTHON_BIN" "${py_args[@]}")

  min=""
  max=""
  sum=0
  for ((i = 1; i <= RUNS; i++)); do
    ms="$(_time_ms "${cmd[@]}")"
    sum="$(awk -v a="$sum" -v b="$ms" 'BEGIN { printf "%.3f", a + b }')"
    if [[ -z "$min" ]] || awk -v a="$ms" -v b="$min" 'BEGIN { exit !(a < b) }'; then
      min="$ms"
    fi
    if [[ -z "$max" ]] || awk -v a="$ms" -v b="$max" 'BEGIN { exit !(a > b) }'; then
      max="$ms"
    fi
  done
  avg="$(awk -v s="$sum" -v n="$RUNS" 'BEGIN { printf "%.3f", s / n }')"
  printf "%-38s  %10s  %10s  %10s\n" "$label" "$min" "$avg" "$max"
done

cat <<'NOTE'

Tips for interpreting results:
  * First run of a fresh interpreter is usually slower because of
    bytecode generation; we set PYTHONDONTWRITEBYTECODE=1 so every run
    is comparable.
  * If `agentstack-cli version` exceeds ~200ms, something at module top
    in src.cli or its eager-import chain is too heavy — profile with:
        python -X importtime -m src.cli version 2> importtime.log
        pip install tuna && tuna importtime.log
  * See docs/performance.md for the lazy-import strategy and the list
    of dependencies that must stay lazy.

PowerShell equivalent (Windows-native, no bash required):
    1..5 | % {
      (Measure-Command { python -c "from src.cli import main; main()" version }).TotalMilliseconds
    } | Measure-Object -Average -Minimum -Maximum
NOTE
