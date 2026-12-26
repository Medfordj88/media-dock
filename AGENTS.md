# Media Dock contributor instructions

Applies to Codex, Antigravity and human contributors. Read [HANDOFF.md](HANDOFF.md) and [ROADMAP.md](ROADMAP.md) before editing. See [README.md](README.md) for operation and [relay/README.md](relay/README.md) for the experimental relay. Follow the user's current task.

## Start safely

- Check git status -sb and git log -5 --oneline. Compare the checkout with the handoff baseline. Preserve local edits. Fetch before assuming a branch is current.
- Development baseline is relay-v0.6.0. Keep other branches separate unless integration is requested. Never infer release status from a branch name.
- Use system Python 3 and GTK4. Keep slow Docker, network and disk work off the GTK thread. Preserve existing settings and optional features across upgrades.
- Keep routine use graphical. Preserve explicit approvals for installs, updates, script execution and sharing. Keep real configs, tokens, pairing codes, logs with private URLs and user data out of Git.

## Finish every change

1. Run relevant checks in HANDOFF.md. Record what actually ran and what still needs a live host.
2. Update HANDOFF.md in the same change for implementation work. Replace stale current-state notes, identify the affected component and leave the next reproducible step.
3. Update ROADMAP.md when priorities, scope, acceptance checks or completion status change. Keep unverified work separate from shipped features. Update the appropriate README for changed behavior.
4. Review git diff --check and staged changes. Include docs in the same commit or PR. Report the branch, commit, tests and any remaining deployment steps. A push is separate from installing or publishing.
5. For an authorized release, update VERSION and CHANGELOG in version.py, check install and upgrade paths and verify the release asset. Respect the relay release gates.
