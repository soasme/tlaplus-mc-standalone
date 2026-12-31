#!/bin/bash
root=$(cd "$(dirname "$0")/.." && pwd)
checker=aemiformal
violation="^Invariant [A-Za-z_][A-Za-z_0-9]* is violated\.$"
# shellcheck source=wrappers/violation-exit.sh
. "$root/lib/violation-exit.sh"
