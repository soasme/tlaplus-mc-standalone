# Keep both output streams live, and inspect them only after the checker exits.
checker_pid=
pending_signal=
stop() {
    # A signal during setup is forwarded as soon as the checker has a PID.
    if [ -z "$checker_pid" ]; then
        pending_signal=$1
        return
    fi
    trap '' HUP INT TERM
    kill -s "$1" "$checker_pid" 2>/dev/null || :
    wait "$checker_pid" 2>/dev/null || :
    wait "$out_pid" "$err_pid" 2>/dev/null || :
    exit "$((128 + $1))"
}
trap 'stop 1' HUP
trap 'stop 2' INT
trap 'stop 15' TERM
work=$(mktemp -d) || exit 1
trap 'rm -rf "$work"' EXIT
mkfifo "$work/out" "$work/err" || exit 1
tee "$work/stdout" < "$work/out" &
out_pid=$!
tee "$work/stderr" < "$work/err" >&2 &
err_pid=$!
(
    # Bash can restore SIGINT in an asynchronous subshell; dash cannot.
    trap - HUP INT TERM
    exec "$root/bin/$checker-native" "$@"
) <&0 > "$work/out" 2> "$work/err" &
checker_pid=$!
if [ -n "$pending_signal" ]; then
    stop "$pending_signal"
fi
wait "$checker_pid"
code=$?
wait "$out_pid" "$err_pid"
if [ "$code" -eq 1 ] && grep -Eq "$violation" "$work/stdout" "$work/stderr"; then
    exit 12
fi
exit "$code"
