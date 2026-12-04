# Experimental domainless relay (not a release)

The original development milestone exposed **only** explicitly selected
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


## Native dashboard preview (single-host development only)

The portal now optionally launches Radarr and Sonarr at separate workers.dev
origins. These two Worker names are dedicated to **one** host ID, not a shared
multi-tenant service. The public portal still accepts status-only hosts. No
native application is enabled on the desktop unless explicitly requested.
The existing paired portal device authorizes a one-use app grant. Every app
request validates the underlying device session and generation; all-device
revocation covers both apps. Each application must require its own native
login even for loopback requests. The agent checks this on every request.

Before deployment, in each local application use Settings > General > Security
to require authentication for all connections (do not disable authentication
for local addresses). A root response of 401 or a redirect to /login is the
current supported login check; an unexpected response fails closed.

From the relay directory:

    node --test protocol.test.mjs native.test.mjs
    node --check worker.mjs
    node --check app-worker.mjs
    /usr/bin/python3 -m unittest test_native_agent -v
    /usr/bin/python3 -m py_compile agent.py native_agent.py

Stop the older foreground agent, then deploy with your existing Workers
subdomain (not a purchased domain):

    bash deploy-native.sh mediadock
    /usr/bin/python3 agent.py run --native radarr sonarr

Refresh the already paired dashboard. Open each card and authenticate with the
application's own account. Return via browser Back or the saved portal URL.
The new app domains may need certificate provisioning. To stop all native
forwarding, stop the agent or restart it without --native. To revoke all
sessions use agent.py revoke. Redeploying the portal without its native vars
also disables app grants and app forwarding.

Limitations: HTTP forwarding only (no app WebSocket upgrade, streaming or
large transfers); SignalR fallback and native login behavior require live
testing. Request bodies limited to 1 MiB, responses to 5 MiB. This is not a
read-only interface: the authenticated user may perform native app actions.
The relay can see traffic; it is not end-to-end encrypted. Dedicated app
origins must never be reassigned to another host without clearing site data.
This preview does not yet solve automatic per-host origin allocation for
a public multi-user release. Do not merge or publish OTA before live testing,
security review and a scalable isolation design.


## Desktop pairing preview

No accounts or additional database. Run the application from the development
checkout (not the installed stable application) after updating the portal
Worker with deploy-native.sh. Stop any manually running relay agent before
enabling the background service. Install python3-websocket and qrencode
if not already present. From the repository root:

    /usr/bin/python3 media_dock.py

Click the network shortcut immediately left of the reachable counter, or choose Remote access in the hamburger menu. Choose local applications,
optionally enable the single-host native Radarr/Sonarr preview, and select
Enable / Apply. The opt-in systemd user service starts at login (before
login requires separately enabled user lingering). Pair device generates a
five-minute single-use QR code. Refresh lists active paired devices; revoke
one device or all devices. Existing anonymous pairs appear as Paired device.
Device authorization tokens are hashed in Durable Object storage; the owner
key remains in the private local configuration. Disabling stops the agent
without deleting paired devices. Closing the settings dialog does not stop it.
The service uses this checkout until the release packaging is redesigned.
Do not delete or relocate the checkout while enabled. The stable installed
app and OTA archive are unchanged. For testing, revoke a device and verify
both portal and native app requests fail. Native origins are still dedicated
to the developer's single host; other hosts can share read-only status.


## Expanded native catalog and full-card navigation

The preview now includes all fourteen known default/discovered media services
(Plex, Seerr, Radarr, Sonarr, Lidarr, Prowlarr, qBittorrent, SABnzbd, slskd,
Soularr, SoulSync, Immich, ROMM, ROMarr). Each has its own Worker origin.
Deployment provisions these fixed names for the existing single host only.
The desktop lists matching configured loopback services; native sharing is
opt-in and requires a successful unauthenticated login check. A status-only
or offline application cannot launch. Every forwarded request still checks
native login locally. The full mobile card is the launch control. Unknown
ports, custom app names, unusual login flows and applications without native
authentication remain status-only. No arbitrary destination forwarding.

Run the existing tests and deploy-native.sh again, restart the desktop
preview, select the desired native apps and Enable / Apply. New domains may
need TLS provisioning. The new probes and applications are not yet verified
against actual installations. Plex streaming, downloads, uploads beyond the
existing size limits, external login redirects, and application WebSockets
are not supported. A successful probe is a preliminary check, not a complete
security audit. Do not expose native dashboards that have local auth bypasses.

Offline or unverified apps do not prevent the agent from starting. The agent
rechecks login eligibility in its status snapshots and again before forwarding;
selecting an app is not enough to expose it until those checks succeed.


## One-list sharing and relay-only authorization

The desktop now uses one selection list. Existing native login enforcement
remains the default. The explicit "Allow access using Media Dock pairing
alone" checkbox authorizes the selected catalog apps even without a verified
native login. Consent is saved only for the selected applications when
Enable / Apply is pressed. Unknown applications remain status-only. Existing
application authentication is unchanged. Anyone with a paired device can
fully control the selected apps; do not share with untrusted users. The
relay is trusted with the proxied content, and this is still a single-host
preview. The owner should verify revocation and unauthenticated access on
the live deployment before relying on relay-only access.
