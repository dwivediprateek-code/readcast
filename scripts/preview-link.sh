#!/usr/bin/env bash
# Shares a local server with the owner's own devices through Tailscale. Never public.
#   preview-link.sh on <local-port>    prints the https link (reuses it if it exists)
#   preview-link.sh off <local-port>   removes that link
#   preview-link.sh list               shows every shared port on this machine
# It never replaces a link that points at another app.
set -euo pipefail
die() { echo "preview-link: $*" >&2; exit 1; }
command -v tailscale >/dev/null || die "tailscale is not installed on this machine"

cmd="${1:-}"; port="${2:-}"
links() { # prints "https-port target" for every shared root path
  tailscale serve status --json | python3 -c '
import json, sys
for host, web in ((json.load(sys.stdin) or {}).get("Web") or {}).items():
    for path, handler in (web.get("Handlers") or {}).items():
        print(host.rsplit(":", 1)[1], handler.get("Proxy", "other") if path == "/" else "other")'
}
host() { tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))'; }
need_port() { [[ "$port" =~ ^[0-9]+$ ]] && ((port >= 1 && port <= 65535)) || die "give the local port, for example: preview-link.sh $cmd 5173"; }

case "$cmd" in
  on)
    need_port
    all="$(links)"
    target="http://127.0.0.1:$port"
    https="$(awk -v t="$target" '$2 == t {print $1; exit}' <<<"$all")"
    if [ -z "$https" ]; then
      for p in $(seq 10443 10499); do
        if ! awk '{print $1}' <<<"$all" | grep -qx "$p"; then https="$p"; break; fi
      done
      [ -n "$https" ] || die "no free port between 10443 and 10499"
      tailscale serve --bg --https="$https" "$target" >/dev/null
    fi
    echo "https://$(host):$https" ;;
  off)
    need_port
    https="$(links | awk -v t="http://127.0.0.1:$port" '$2 == t && $1 >= 10443 && $1 <= 10499 {print $1; exit}')"
    [ -n "$https" ] || die "no preview link points at port $port"
    tailscale serve --https="$https" off >/dev/null
    echo "preview-link: removed the link to port $port" ;;
  list) tailscale serve status ;;
  *) die "usage: preview-link.sh on|off <local-port>, or list" ;;
esac
