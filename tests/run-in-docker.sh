#!/usr/bin/env bash
# Runs all tests in disposable containers based on Debian 12, the base system of
# UGOS. The project is mounted read-only. The test sections are split into parts
# that run at the same time.
set -eu
cd "$(dirname "$0")/.."
parts=4
image=ugvm-backup-tests

docker build -q -t "$image" - >/dev/null <<'EOF'
FROM debian:12
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
    qemu-utils python3 shellcheck tzdata whiptail curl ca-certificates openssl procps ncurses-base >/dev/null
EOF

logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
pids=()
docker run --rm -v "$PWD:/src:ro" "$image" shellcheck -S warning /src/ugvm-backup.sh >"$logs/shellcheck" 2>&1 &
pids+=("$!")
for ((part = 0; part < parts; part++)); do
  docker run --rm -v "$PWD:/src:ro" "$image" bash /src/tests/run-tests.sh --part "$part/$parts" >"$logs/$part" 2>&1 &
  pids+=("$!")
done

failed=0
for pid in "${pids[@]}"; do
  wait "$pid" || failed=1
done
cat "$logs/shellcheck"
for ((part = 0; part < parts; part++)); do
  cat "$logs/$part"
done
awk '/^[0-9]+ passed, [0-9]+ failed$/ { p += $1; f += $3; n++ } END { printf "\nTotal: %d passed, %d failed in %d parts\n", p, f, n }' "$logs"/[0-9]*
exit "$failed"
