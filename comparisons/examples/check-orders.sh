#!/usr/bin/env bash
# Supply a SQL client that reads stdin and prints tab-separated rows without headers.
set -euo pipefail
if (( $# == 0 )); then
    echo 'Usage: check-orders.sh CLIENT [CLIENT_OPTIONS...]' >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
"$@" < "$here/order-replay.sql" | diff -u "$here/order-replay.tsv" -
echo 'PASS: all 10 order checkpoints match'
