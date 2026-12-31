#!/bin/bash
root=$(cd "$(dirname "$0")/.." && pwd)
checker=tla-rs
violation="^Invariant [0-9]+ \([A-Za-z_][A-Za-z_0-9]*\) violated!$"
# shellcheck source=wrappers/violation-exit.sh
. "$root/lib/violation-exit.sh"
