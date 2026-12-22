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

## Isolated writer transition rehearsal

Run from this directory with Node 24.1+ or 26 and Python 3.12+. Install dev dependencies with `npm ci --ignore-scripts`, then run `npm run test:writers`. The test needs no project configuration, credentials, running collector, generated Convex client, browser or service. It accepts no database or deployment argument. Use this command alone for the rehearsal. The setup, publication and recovery commands above are for a real installation.

### Writer inventory

This inventory covers the standalone source and the inspected split Mac installation. Other processes with direct file access can bypass these entry points. Recheck those before any writer switch.

| Producer | Standalone | Split installation |
| --- | --- | --- |
| Settings | `storage.py configure()` validates and replaces settings row 1. Even `config()` can create settings and actions tables, including calls from the server, report and collector. | Managers edit the external portfolio definition. The installed collector reads JSON. No equivalent SQLite settings row was present. |
| Collector | `portfolio.py _snapshot()` replaces snapshots for the current integer second, stages current milestones, archives removed keys with removal time and rebuilds the current projection in one commit. A removed stream can retire its milestones. | Appends snapshot rows even in the same second. Upserts and retires milestones per reported stream. A stream absent from configuration is never visited by that loop. |
| Manager reports | Per-stream JSON supplies the milestone projection. A missing or unreadable report retains prior rows for a configured stream. A valid empty list retires them. | Same distinction for a configured stream. Validate report identity, required fields, unique keys and completeness before permitting retirement. |
| Decisions | `portfolio.py sync_decisions()` imports untagged Markdown decisions into actions in a second commit. | Same import with a different default stream. Both use a summary prefix heuristic that can collapse distinct events or admit duplicates within a batch. |
| Direct log | `log.py` creates actions if needed, inserts and commits an action, then appends a tagged line to decisions.md. | Same two-step write to split locations. Retrying this CLI directly can duplicate actions. A crash can leave only the SQLite row. |
| Other local state | The server triggers collector and report jobs. The quota sampler appends history JSONL. Reports generate HTML. The watcher writes trigger and log files. | Also account for the server's owner-answer file and watcher state. Manager definitions, goals, budgets, notes and batch markers are file inputs. |

Electron consumes the loopback service. Snapshot and audit reads use read-only SQLite connections, as does the inspected workstream export. The watcher and activity tools query a separate thread database. The cloud publisher reads Portfolio SQLite and can create a separate backup database. It posts encrypted history and a replacement head. None of those readers coordinates the individual action, settings or collector commits.

### What the test proves

1. Real standalone Python commands run with a private temporary home, live integrations disabled and synthetic inputs. The collector clock is pinned to test same-second replacement. The suite exercises settings replacement, decision import, direct logging, history, absent reports, explicit retirement and a duplicate-key failure after a staged log write.
2. The proposed coordinator restores a private working copy from a verified parent. It stages changes there and commits one encrypted proposal to a disposable SQLite outbox before attempting delivery. The operation ID binds to the original intent. An identical retry reuses the proposal. A changed intent or second pending job is rejected. A failed stage cannot affect the accepted state.
3. The actual Portfolio HTTP handlers, schema, queries and mutations run in process through `convex-test`. The generated internal reference is supplied by the SDK. Public fixture values replace credentials in the test process. The test uses gzip, version HMAC, AES-GCM with version as associated data, separate reader and writer roles, immutable archive reads, multipart head assembly and compare-and-swap against the saved parent.
4. Faults cover unavailable delivery, bad archive readback, interruption after archiving, loss of the commit reply, stale and competing parents, duplicate retries and authentication failure on altered version data. Reopening the outbox simulates a coordinator restart. Archive acceptance alone proves nothing about stored bytes. A conflicting block ID returns success while retaining the first value. Verify the block before publishing its reference.
5. Rollback restores the **latest accepted** database, manager input and decision file into a fresh directory. The test verifies file bytes, SQLite integrity and every row in five tables, resumes local logging and collection, and checks that remote state has stayed fixed. The rejected stale intent stays quarantined.

### Limits and cutover requirements

The deployed design is still a single Mac publishing a read replica. Its publisher reads the current remote version before replacing a snapshot. It does not implement this outbox, operation ledger, authoritative writer fencing or conflict resolution. A fresh read cannot establish that an older local edit descends from that head. Never retry a rejected proposal by substituting the latest parent.

The rehearsal uses a small encrypted recovery block containing a closed SQLite image and two source files. The manifest is test-only and incompatible with the phone reader. Production uses structured rows, rendered pages and ordered snapshot and quota blocks. Real deployment scheduling, durable cloud outages, live collector code, filesystem crash consistency, multi-device ownership and restoration at production size are untested. No real deployment is contacted.

Before a switch, route **every** producer through a single fenced writer, including schema initialization, file edits and background refreshes. Persist operation IDs across coordinator replacement, make file and database effects recoverable together, define conflict reconciliation and retain a monotonic generation or epoch to prevent reuse of a previous head. Preserve the production reader schema and archive limits. Verify authenticated restore of all inputs and history in a separate non-production environment, including installed collector behavior, competing writes and interrupted recovery.

For rollback, fence the remote writer first, stop local producers, account for every pending operation and restore the latest acknowledged generation into an isolated directory. Compare current and retired keys, snapshots, settings, log entries, decision files and quota history. Regenerate and check desktop and phone views. Resume exactly one writer only after those checks pass. Keep the original backup, rejected proposals and receipt until reconciliation is complete.
