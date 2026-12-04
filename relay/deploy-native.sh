#!/usr/bin/env bash
# Developer-only single-host preview. Does not change the installed Media Dock.
set -euo pipefail
cd "$(dirname "$0")"
HOST_ID=$(/usr/bin/python3 agent.py host-id)
SUBDOMAIN=${1:?Usage: bash deploy-native.sh workers-dev-subdomain}
[[ "$HOST_ID" =~ ^[a-f0-9]{64}$ && "$SUBDOMAIN" =~ ^[a-z0-9-]+$ ]] || exit 1
# The portal's existing namespace/migration is preserved.
npx --yes wrangler deploy --var "NATIVE_HOST_ID:$HOST_ID" --var "NATIVE_SUBDOMAIN:$SUBDOMAIN"
APPS=$(node -e 'console.log(Object.keys(JSON.parse(require("fs").readFileSync("apps.json","utf8"))).join(" "))')
for APP in $APPS; do
    CONFIG=$(mktemp --suffix=.toml "$PWD/.native-$APP-XXXXXX")
    trap 'rm -f "$CONFIG"' EXIT
    cat > "$CONFIG" <<EOF
name = "media-dock-$APP"
main = "app-worker.mjs"
compatibility_date = "2026-11-01"
workers_dev = true
preview_urls = false
[vars]
APP = "$APP"
NATIVE_HOST_ID = "$HOST_ID"
APP_ORIGIN = "https://media-dock-$APP.$SUBDOMAIN.workers.dev"
[[durable_objects.bindings]]
name = "HOSTS"
class_name = "Host"
script_name = "media-dock-relay"
EOF
    npx --yes wrangler deploy --config "$CONFIG"
    rm -f "$CONFIG"
    trap - EXIT
done
