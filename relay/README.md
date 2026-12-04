# Experimental domainless relay (not a release)

This first development milestone intentionally exposes **only** explicitly selected
local TCP-port reachability, not native dashboards, Docker controls or file access.
It does not change the installed Media Dock or the Cloudflare Tunnel implementation.

Architecture: one HTTPS Worker on workers.dev, one Durable Object per host, one
outbound TLS WebSocket per agent. A locally generated 256-bit owner key determines
the host ID; a five-minute, one-use pairing link exchanges for a secure HttpOnly
cookie. Device sessions expire after 30 days; the owner can revoke all devices.
The relay sees service names and status. This is TLS transport, not end-to-end
encryption. Do not share the owner credential file or pairing link.

## Developer-only setup

Deploy from this directory with a recent Wrangler (Cloudflare account required
for the developer, not paired users). Review free-tier limits before deployment.

    npx wrangler login
    npx wrangler deploy

On the host install the websocket-client Python package from the distro
(e.g. python3-websocket on Ubuntu) and optionally qrencode. Replace the origin
below with the actual deployed Worker origin.

    python3 agent.py init https://YOUR-WORKER.YOUR-SUBDOMAIN.workers.dev Radarr:7878 Sonarr:8989
    python3 agent.py run

From another terminal in the same directory:

    python3 agent.py pair

Scan the QR or open the one-time link on the phone. Use the browser dashboard
over cellular data. The status indicates TCP reachability, not app health.
Revoke all device sessions with:

    python3 agent.py revoke

Stopping the agent stops status updates. This is a manual foreground test;
no systemd service or Media Dock settings changes are installed yet.

## Tests and release gates

    node --test protocol.test.mjs
    node --check worker.mjs
    python3 -m py_compile agent.py

These checks are not substitutes for deployed integration testing. Verify
one-time pairing, expiry, revocation, reconnect, isolation between two host IDs,
cookie security and free-tier capacity. Before forwarding native dashboards,
resolve per-application browser origin isolation, cookie handling, redirects,
WebSockets and native authentication. Do not expose all apps on a single
untrusted origin and do not add arbitrary URL forwarding. Add local settings,
systemd integration and per-device management after the transport is validated.
Do not publish OTA or merge this experimental branch before those gates pass.
