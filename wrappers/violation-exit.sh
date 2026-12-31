# Keep both output streams live, and inspect them only after the checker exits.
work=$(mktemp -d) || exit 1
trap 'rm -rf "$work"' EXIT
mkfifo "$work/out" "$work/err" || exit 1
tee "$work/stdout" < "$work/out" &
out_pid=$!
tee "$work/stderr" < "$work/err" >&2 &
err_pid=$!
"$root/bin/$checker-native" "$@" > "$work/out" 2> "$work/err"
code=$?
wait "$out_pid" "$err_pid"
if [ "$code" -eq 1 ] && grep -Eq "$violation" "$work/stdout" "$work/stderr"; then
    exit 12
fi
exit "$code"
