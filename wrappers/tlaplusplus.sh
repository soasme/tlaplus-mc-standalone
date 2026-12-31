#!/bin/bash
root=$(cd "$(dirname "$0")/.." && pwd)
checker=tlaplusplus
violation="^violation=true \([1-9][0-9]* violations found\)$"
# shellcheck source=wrappers/violation-exit.sh
. "$root/lib/violation-exit.sh"
