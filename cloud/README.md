# Private read replica

Electron keeps its loopback server and the Mac remains the sole writer. The collector builds its snapshot, milestone projection, quota history and reports locally. The action log also has direct SQLite writers. A LaunchAgent takes a consistent SQLite read, checks manager files, the desktop API, batch markers and rendered overview, then publishes an encrypted generation to a dedicated Convex project. A sleeping Mac, a stopped server or a failed check leaves the last verified generation on the phone. The page shows the snapshot time and marks it stale after three minutes.

The shell is public. Only a random owner key can unlock the data. The browser derives a read credential and a separate AES-GCM key from the high-entropy key. Convex checks hashes of separate reader and publisher credentials. Only internal functions access tables. The web client keeps secrets in memory and polls every 30 seconds while visible. Lock or close the tab after use. Trust the operator serving the JavaScript, who could change the login page. Anyone with the owner key has full read access, including archived data. Use a password manager. Never put a key in a URL, Git, shell arguments or logs.

## Setup

Use a separate project and a fresh production deployment. Run from this directory with Python 3.12+, cryptography, npm, a signed-in Convex CLI and Chrome. Verify the selected project before deploying. Never point at a shared app's deployment.

1. Run `npm ci`. Configure this directory's ignored .env.local with the dedicated CONVEX_DEPLOYMENT. Run `npx convex deploy -y --typecheck disable`.
2. Run `python3 sync.py init https://YOUR-DEPLOYMENT.convex.site` with the actual site address. This creates a new private ~/.portfolio-cloud directory. Back up the owner key securely. Run `npx convex env set --prod --from-file ~/.portfolio-cloud/hashes`.
3. Start the local collector and wait for current reports, including quota history. Use the server's PORTFOLIO_HOME and PORTFOLIO_PORT. For split installations set PORTFOLIO_REPORTS to the separate configuration and reports directory. PORTFOLIO_UNREPORTED may list comma-separated streams explicitly known to have no report and null progress. Missing manager files otherwise block publication. Review any previously unreported stream when its first report lands.
4. Run `python3 test_gate.py`, then `python3 sync.py --backup`. Review ~/.portfolio-cloud/audit.log for routing, freshness and coverage findings. The publisher checks every current key, value, progress count, pending batch and exported snapshot. Unrelated editorial and assignment findings stay in the log. Run `python3 restore.py ~/.portfolio-cloud/backup-TIMESTAMP` against the new backup before enabling the job. This downloads and checks every table and file. Run `node verify.mjs` for auth, mobile and desktop layout checks.
5. Run `python3 install.py` to copy the publisher and audit into the private directory and register a 60-second macOS LaunchAgent. Inspect receipt.json, publisher.err and `launchctl print gui/$(id -u)/local.portfolio.publisher`. Installation copies the current scripts. Reinstall after changes.

## Recovery

Stop publication with `launchctl bootout gui/$(id -u)/local.portfolio.publisher` and move ~/Library/LaunchAgents/local.portfolio.publisher.plist out of LaunchAgents. Revoke remote access with `npx convex env remove READER_HASH --prod` and `npx convex env remove WRITER_HASH --prod`. Local operation continues unchanged. Use fresh credentials and re-encrypt from trusted local sources after a compromise. Revocation cannot recall downloaded copies.

Backups include the SQLite database and captured inputs and reports. They exclude unrelated local files and credentials. Keep them private. Before revocation, `python3 restore.py` can also produce a decrypted ~/.portfolio-cloud/export.json without overwriting existing files. Check against a matching generation with the repository audit tool. Restore in isolation and stop local writers before replacing any live files.

Convex stores current tables as encrypted JSON, with retired milestones in a separate array. Immutable history blocks hold full groups of 2,000 snapshots and 500 quota samples. A single transactional head selects the live remainder and references verified blocks. New blocks are read back before publication. Every run decrypts and compares the live document after publication. A backup run also rechecks old blocks. The owner interface displays inert report text and tables, without local scripts, interactive charts or write controls. Monitor bandwidth, storage and receipt size. The live payload is limited to 4 MB base64 and each archive block to 900 KB. Oversized writes fail closed.

## Compare the phone and Electron

From this directory, use the collector environment described above and set PORTFOLIO_APP to the installed Electron source directory if it differs from ~/.onco-modal/portfolio-app. Use Chrome and the installed macOS Electron binary. Run these checks separately from installation.

- `node parity.mjs --candidate` tests local reader code against an encrypted in-memory capture without publishing.
- `node parity.mjs` waits up to 95 seconds for the collector and a verified production receipt to agree. It authenticates, checks the packet digest and compares the view, desktop report bodies, quota and changelog source. It replays that packet into the deployed reader and the same desktop responses into an isolated Electron profile with protocol registration disabled. This freezes both sides while the collector runs. A generation mismatch fails the check. Retry after a successful publisher run.
- `node verify.mjs --refresh` uses the live service without replay. It checks rejected credentials and roles, unlock, lock, mobile widths, and a new generation appearing in the reader and publisher receipt. Allow up to 150 seconds for a changed generation. Omit --refresh for a smoke test.

The comparison checks report text, headings, table cells, schedule labels, overview grouping, activity, progress, current milestone names and statuses, provider readings and risk, and ordered changelog subsets. It excludes desktop-only navigation, relative refresh timers, chart geometry, scripts and write controls. Test output contains counts and generation identifiers. Keep debug logging and tracing disabled. The private payload goes through a pipe, never through a command argument or a committed fixture.
