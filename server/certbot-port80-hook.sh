#!/usr/bin/env bash
set -euo pipefail

STATE_DIR=/run/protocol-vpn-port80
ACTION="${1:-}"
if [[ -z $ACTION ]]; then
    case "$0" in
        */pre/*) ACTION=pre ;;
        */post/*) ACTION=post ;;
    esac
fi

if [[ $ACTION == pre ]]; then
    pid="$(ss -ltnp 'sport = :80' | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -n1)"
    [[ -n $pid ]] || exit 0
    install -d -m 0700 "$STATE_DIR"
    readlink -f "/proc/$pid/cwd" > "$STATE_DIR/cwd"
    cp "/proc/$pid/cmdline" "$STATE_DIR/cmdline"
    chmod 0600 "$STATE_DIR/cwd" "$STATE_DIR/cmdline"
    kill "$pid"
    for _ in {1..40}; do
        kill -0 "$pid" 2>/dev/null || exit 0
        sleep 0.25
    done
    exit 1
elif [[ $ACTION == post ]]; then
    [[ -f $STATE_DIR/cmdline && -f $STATE_DIR/cwd ]] || exit 0
    mapfile -d '' -t args < "$STATE_DIR/cmdline"
    cwd="$(<"$STATE_DIR/cwd")"
    cd "$cwd"
    nohup "${args[@]}" >/dev/null 2>&1 &
    rm -rf "$STATE_DIR"
    for service in quic-relay.service tls-relay.service; do
        if systemctl is-active --quiet "$service"; then
            systemctl restart "$service"
        fi
    done
else
    echo "Использование: $0 pre|post" >&2
    exit 2
fi
