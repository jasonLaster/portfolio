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

Run from this directory with Node 24.1+ or 26, Python 3.12+ and cryptography. Install dev dependencies with `npm ci --ignore-scripts`, then run `npm run test:writers`. The test needs no project configuration, credentials, running collector, generated Convex client, browser or service. It accepts no database or deployment argument. Use this command alone for the rehearsal. The setup, publication and recovery commands above are for a real installation.

### Writer inventory

This inventory covers the standalone source and the inspected split Mac installation. Other processes with direct file access can bypass these entry points. Recheck those before any writer switch.

| Producer | Standalone | Split installation |
| --- | --- | --- |
| Settings | `storage.py configure()` validates and replaces settings row 1. Even `config()` can create settings and actions tables, including calls from the server, report and collector. | Managers edit the external portfolio definition. The installed collector reads JSON. No equivalent SQLite settings row was present. |
| Collector | `portfolio.py _snapshot()` replaces snapshots for the current integer second, stages current milestones, archives removed keys with removal time and rebuilds the current projection in one commit. A removed stream can retire its milestones. | Appends snapshot rows even in the same second. Upserts and retires milestones per reported stream. A stream absent from configuration is never visited by that loop. |
| Manager reports | Per-stream JSON supplies the milestone projection. A missing or unreadable report retains prior rows for a configured stream. A valid empty list retires them. | Same distinction for a configured stream. Validate report identity, required fields, unique keys and completeness before permitting retirement. |
| Decisions | `portfolio.py local_decisions()` imports untagged Markdown decisions into actions in a second commit. | Same import with a different default stream. Both use a summary prefix heuristic that can collapse distinct events or admit duplicates within a batch. |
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

Default operation remains a single Mac publishing a read replica. Without explicit activation, the publisher reads the current remote version before replacing a snapshot. A fresh read cannot establish that an older local edit descends from that head. The optional ownership protocol below fences publication of production-format packets. The separate local writer experiment does not coordinate the installed SQLite or file producers.

The local writer experiment uses a small encrypted recovery block containing a closed SQLite image and two source files. The manifest is test-only and incompatible with the phone reader. Production uses structured rows, rendered pages and ordered snapshot and quota blocks. Real deployment scheduling, durable cloud outages, live collector code, filesystem crash consistency, multi-device ownership and restoration at production size are untested. No real deployment is contacted.

Before a switch, route **every** producer through a single fenced writer, including schema initialization, file edits and background refreshes. Persist operation IDs across coordinator replacement, make file and database effects recoverable together, define conflict reconciliation and retain a monotonic generation or epoch to prevent reuse of a previous head. Preserve the production reader schema and archive limits. Verify authenticated restore of all inputs and history in a separate non-production environment, including installed collector behavior, competing writes and interrupted recovery.

For rollback, fence the remote writer first, stop local producers, account for every pending operation and restore the latest acknowledged generation into an isolated directory. Compare current and retired keys, snapshots, settings, log entries, decision files and quota history. Regenerate and check desktop and phone views. Resume exactly one writer only after those checks pass. Keep the original backup, rejected proposals and receipt until reconciliation is complete.

## Recover a production-format packet in isolation

The recovery command reads an authenticated snapshot and its immutable blocks using only the reader credential. It does not use the writer credential or start the collector. It needs the existing private owner and site files, Python 3.12+ and cryptography. Choose an existing trusted, local, non-synced parent outside every installation and checkout. Allow space for the **decrypted** database, history and reports, and memory for the full generation. From the cloud directory run one of the following, replacing the example path.

```sh
python3 recover.py --layout split --parent /path/to/private-recovery-area
python3 recover.py --layout standalone --parent /path/to/private-recovery-area
```

Select the original layout explicitly. A settings row and a JSON definition are distinct sources. Neither is synthesized from the other. Each invocation reserves a new random, owner-only child directory. The command prints only its basename on success. Do not use a live source directory as the parent. Keep the entire result private, including the manifest. Captured HTML may contain executable local scripts. Do not serve it or open it directly.

- Both layouts put the database and available manager JSON under `portfolio/`. Split recovery places the definition, goals, budget, history and generated HTML under `pace-governor/`. Standalone recovery places those files in `portfolio/`.
- `reader/` retains the captured view, quota and any corrected page fragments separately. These preserve display facts such as batch status that cannot be derived from SQLite alone.
- `manifest.json` records the verified head, ordered block IDs, table counts, quota sample count, file hashes, absent inputs and known sources outside the packet. It is written last. Its status describes packet recovery only. Protect it alongside the files. Local checksums are not an independent signature.
- Missing settings, retired-row tables, manager reports and optional files remain absent. A missing report is only consistent with a stream that has no reported progress and no current milestone rows. Inconsistent evidence fails recovery. An absent input does not imply an empty file, no activity or no history. The original decisions Markdown, owner answers, external batch markers, notes, cost inputs, thread database, provider logs, source file times and credentials require independent custody. The restored SQL schema preserves captured values and row order, not SQLite page layout, original row IDs or journals.

A run pins one authenticated head, checks each referenced block against its ID, rejoins the snapshot and quota tails, then checks SQL integrity and exact logical readback. If a download or check fails, retry in the same parent. The next run reads the then-current head and creates a new child. Compare generation IDs before treating two attempts as equivalent. A directory without the final manifest is incomplete even if it contains a database or a pending marker. Leave it isolated. No run repairs or replaces a prior directory. This command does not fence writers, reconcile missing changes, install recovered state or authorize a cutover.

### Test without accessing a deployment

With Chrome and the cloud dev dependencies installed, run `python3 -m unittest -v test_recovery test_gate`. No local credentials, server or Convex project are required. The suite feeds synthetic captures through the actual publisher with an in-memory transport. It checks read-only requests, split and standalone layouts, archive corruption and substitution, missing blocks, SQL and file parity, interrupted recovery and fresh retries. The Chrome test intercepts every page request and compares the unchanged reader on the original and re-encoded recovered packet. Current SQL values and quota history come from disk, with display metadata and report fragments retained from the packet. This verifies reader compatibility. It does not regenerate missing source material or exercise a live Mac, a cloud deployment or a physical phone.

## Optional single-writer publication

This protocol applies to the existing encrypted snapshot and archive HTTP path. The reader, packet format and reader credential are unchanged. With no ownership rows and no local publisher binding, existing Macs keep the original writer-token and parent-version behavior. Installing the code alone does not activate ownership. Once activated, legacy writes fail closed, including archive appends. The server still requires the original writer credential on all publication requests.

### Activate or transfer ownership

Rehearse the following on an isolated deployment first. The steps describe future administration. Running the tests requires none of them.

1. Stop the scheduled publishers. Back up and independently verify the current packet and source files. Check pending local work and reconcile the target Mac against the accepted generation, including local-only inputs. Keep other producers stopped during handoff. Use the matching backend and publisher revision. The installed LaunchAgent runs a copy, so updating the checkout alone leaves the old publisher in place.
2. Provision a fresh independent 32-byte random machine credential through secure local provisioning. Store its lowercase 64-character hexadecimal representation in the new publisher's private `~/.portfolio-cloud/publisher` file, mode 0600. Keep the original owner and writer files separate. Do not clone this credential or use the reader or writer token as the machine credential. Provide only the SHA-256 hex digest of the **hex text without trailing whitespace** to the administrator. Never put raw keys in arguments, logs or Git.
3. In the intended deployment's administrative function runner, invoke internal query `store:status` with `{}`. Compare its epoch, sequence and version with the reconciled generation. Epoch zero denotes legacy mode. The empty initial version is an empty string. Invoke internal mutation `store:takeover` with those exact three fields and `publisherHash` set to the new digest. This is an administrative compare-and-swap. A stale position or reused digest fails. The mutation keeps the current head and archive, advances the epoch and resets its sequence to zero. There is no public takeover route. If acknowledgement is lost, check status and the ownership record before taking further action.
4. With the matching site and credentials on the new Mac, run `python3 sync.py --adopt EPOCH HEAD_VERSION` using the **returned** epoch and version. Pass `""` for an empty version. Adoption only verifies the binding and records its initial position locally. It cannot attach to a nonzero sequence or replace an existing journal. Never remove a journal to bypass a conflict.
5. Run a foreground `python3 sync.py --backup` and compare the receipt's epoch, sequence and version with administrative status. Verify recovery, reader parity and the backup before enabling one scheduled publisher. Keep the administrator's access separate from the publisher. Revoking the writer hash still blocks publication.

### Retry and rollback

The publisher locks the local job and checks the saved position before capture. It rejects a changed parent or older snapshot timestamp. Before sending a changed head, it commits the exact ciphertext, operation ID and parent to the private SQLite journal `ownership.db`. Each head transaction checks the machine binding, epoch, sequence and previous version, writes an immutable operation receipt, advances the sequence and replaces the encrypted head together. A repeated content version cannot rewind the sequence. Archive writes also require the current position, use immutable content IDs and retain their existing readback checks.

After interruption, run the same publisher with its original journal. It retries pending bytes before capturing more work. An exact retry within the same epoch returns success without moving the head. A changed operation payload or stale credential fails. The publisher requires exact readback and the expected next position before clearing pending work. If a newer head has already superseded it, even a previously accepted operation needs reconciliation. Do not substitute a freshly fetched parent or retry with a new ID to force acceptance.

On a conflict, stop the job and preserve the journal and credentials privately. Compare the pending operation ID, parent, epoch, sequence, version and SHA-256 of the base64 ciphertext text with the administrative operations table. Reconcile missing local work against the latest accepted restore. To roll back ownership, follow the same takeover procedure on the previous host with a **new** credential and higher epoch. Archive its reconciled old journal and credential outside the active directory before adoption. Retain the latest data. Never delete ownership or receipt rows, clear the fence, or revert to backend code that ignores it.

The authority is the machine credential. A copied credential and journal can compete for the next write. Only one proposal for a position can win. Protect both files. The backend cannot inspect encrypted business state, prevent an authorized publisher from submitting semantically obsolete inputs, or coordinate independent SQLite and file writers. Operation and ownership history currently grow without pruning. Plan retention before sustained use. Recovery of a reader packet alone does not recover administrative ownership or pending work.

### Isolated verification

`npm run test:writers` includes a Python-to-Convex integration over private pipes. It uses real publisher code, synthetic captures, disposable SQLite journals and the actual HTTP handlers and mutations under in-memory `convex-test`. It kills the publisher before delivery and after acceptance, checks identical retries, races two Python processes with the same binding, changes ownership during capture, exercises receipt conflicts and repeated head versions, and transfers authority back under a fresh epoch. The suite starts no services and does not verify deployed permissions, physical disk durability, real network faults or installed scheduling.

### Disk-backed local handoff

Run `npm run test:handoff` in this directory. Use Python 3.12+ with cryptography, Node 24.1+ or 26, Chrome and the locked npm dependencies including dev dependencies. The newest precompiled binary already under `~/.cache/convex/binaries/` must support `keygen admin-key` and the SQLite, origin, site and beacon flags. The test does not download a backend. It prints the binary revision and elapsed time at completion.

The test selects two free IPv4 loopback ports. It creates a private temporary home, copies the functions and installed dependencies into an isolated project and gives the CLI only a locally generated self-hosted target. It disables the backend beacon and points the control plane at loopback. It uses disposable credentials throughout. Do not enable debug traces or capture process arguments. No project environment files, installed publisher configuration, hosted deployment or real workstream inputs are required.

1. Deploy to the temporary backend and seed an encrypted generation with the legacy Python publisher. Activate ownership, bind the first publisher and verify that the unfenced publisher receives HTTP 409.
2. Exit the publisher immediately after the backend accepts a changed head, before local acknowledgement. Stop the backend, check SQLite integrity and restart it against the same disk files without redeploying or resetting its environment. Require the same ownership position and a byte-identical retry with no second sequence increment.
3. Recover eight snapshot and five quota blocks plus their tails and compare the split restore to the complete synthetic capture. Check anonymous rejection, unlock, workstream details, quota, reports, activity and lock in a 390-pixel Chrome window.
4. Hand off to another publisher. Require rejection of the retired machine even when supplied the latest head, epoch and sequence. Return authority to the first home with a new credential and epoch, retain the accepted head, reject the second machine and verify that a new publication can be restored and read.

Only the local capture is synthetic. The test uses the Python publication and recovery code, deployed HTTP actions and Convex transactions over loopback. The publisher crash is injected after HTTP acceptance. The backend restart is controlled. This test does not establish power-loss safety, hosted behavior, actual Mac source reconciliation or a production cutover. The harness terminates its backend, checks that the ports closed and removes the disposable directory on normal exit or handled failure. An uncatchable termination of the harness itself can leave local resources behind.

## Split Mac source preflight

Use this before transferring a publisher. The replica cannot establish which revision of an unreplicated file was present at publication. A first capture establishes a separate local baseline. **No result authorizes a handoff.** The tool never stops producers, updates the publisher, changes the schedule, installs recovered files or contacts external evidence sources.

Run from this directory with Python 3.12+ and cryptography. For offline use, set `PIN` to a trusted split recovery directory with its original verified manifest, `MAC` to the parent of the two local data directories, `PUBLISHER` to the publisher directory and `PRIVATE` to an existing trusted, non-synced destination outside the checkout, installation and pin. The default source locations are the installed split Mac and publisher directories.

```sh
python3 -B preflight.py check --pin "$PIN" --mac "$MAC" --publisher "$PUBLISHER"
python3 -B preflight.py backup --pin "$PIN" --mac "$MAC" --publisher "$PUBLISHER" --parent "$PRIVATE"
# Set ARCHIVE to the full path of the new sidecars directory.
python3 -B preflight.py check --pin "$PIN" --mac "$MAC" --publisher "$PUBLISHER" --archive "$ARCHIVE"
python3 -B preflight.py rollback --pin "$PIN" --archive "$ARCHIVE" --parent "$PRIVATE"
```

Only `python3 -B preflight.py live-check` performs network reads. It uses the local reader proof for authenticated GETs to the configured Convex site, rejects redirects, downloads one head and its referenced blocks, and runs the split recovery, comparison, backup and rollback checks in a fresh temporary tree. It prints aggregate results and removes the tree. It takes no path overrides and keeps no backup.

### Interpret the comparison

- `matched` means the captured database and replicated source inputs agree. Generated HTML differences are counted separately. A changed derived page needs review before activation.
- `append-only` requires an unchanged prefix and newer complete snapshot groups with the same stream membership, priorities and progress, or strictly newer quota samples. Those new observations are **not** included in the pinned rollback. Obtain a fresh pin to keep them.
- `conflict` (exit 2) blocks a backup. Check rewritten history, action or milestone changes, missing or changed source files, unmatched decision lines, receipt or journal mismatch, a pending operation, or differences from an explicitly supplied sidecar baseline. A newer receipt requires a fresh pin. A pending journal requires operation reconciliation, never deletion. Other errors (exit 1) also stop recovery. The tool retries unstable captures up to three times and refuses SQLite journal/WAL state because immutable reads could miss changes.
- A legacy publisher has no ownership journal. Pending status is unknown in that case. A matching local journal does not verify remote ownership. File identity, size, modification and change times bracket the capture. They detect concurrent writes but cannot prevent a subsequent write. Independently quiesce and reconcile the collector, direct action log, manager edits, owner-answer endpoint, quota and report jobs, watcher and scheduled publishers before any actual transition.

### Custody and rollback limits

The supplemental archive includes only decisions Markdown, cost estimates, portfolio notes, batch-marker configuration and the optional owner-answer JSONL. This split-installation check requires the first four. Missing answers are recorded without creating an empty file. Tagged decisions are checked against logged summaries and reasons, and untagged imports against stored summaries. Neither establishes an original source timestamp or a unique decision identity. Baseline checks compare bytes and the notes timestamp used by the desktop.

The backup records the exact recovery manifest digest, generation, sidecar hashes and times. A rollback verifies that pairing and creates a new private split directory from the pinned SQL rows and source files plus the captured sidecars. It does not replace the live directories or migrate authority. Retain the original recovery for the reader fragments. Treat both directories as sensitive plaintext. Keep their manifests under independent custody. Local checksums alone cannot authenticate a rewritten manifest. Review free text for secrets before retaining any backup. Common credential patterns and linked inputs are rejected, but pattern checks cannot recognize every secret.

Batch paths are configuration only and are never followed. Batch results, external evidence, raw thread and provider logs, traces, Git data, webhook credentials, owner keys, publisher journals, trigger and compliance state, schedules, automation definitions and installed programs remain outside this backup. Resolve those dependencies separately. Run `python3 -B -m unittest test_preflight test_gate test_recovery` for the synthetic checks.

## Local maintenance for a producer handoff

Use the same existing local directory containing `portfolio.db` for every job and controller. The standalone default is `~/.portfolio`. From this directory, with the actual data root selected explicitly, run each step separately.

```sh
export PORTFOLIO_HOME="$DATA_ROOT"
python3 -B ../pace-governor/maintenance.py pause --timeout 120
python3 -B ../pace-governor/maintenance.py status
```

Require successful `pause` and `paused` status. A persistent `.portfolio-paused` directory closes admission before waiting for the exclusive directory flock. Shared locks cover entire jobs, including SQLite commits, report replacements, decision appends, publisher acknowledgements and the last inherited child. Only trusted synchronous children receive the open descriptor. Normal producers can still run concurrently. The separate `.portfolio-control` file serializes controllers. Keep both names and the directory inode intact. Use local filesystems with working directory flock.

A timeout, busy controller, unexpected exit or lock error blocks the handoff. Check status and retry pause. An interruption before marker creation may leave the system active. Once created the marker survives controller or producer exits and process restarts. Never infer a complete transaction from an abandoned lock. Check for partial file writes, SQLite recovery, missing decision lines, pending journal entries and unacknowledged remote requests. A paused server serves existing reports and snapshot reads. Refresh requests do no work and the changes API reports maintenance. A paused publisher exits before reading its secrets. Stop any automatic retries separately before transferring ownership.

1. Coordinate other writers below and confirm the installed versions. Pause on every participating machine. Keep a single operator in charge of resume.
2. Perform the split preflight above against one verified generation. Preserve the private pin, supplemental backup and prior installation. Compare again against the archive and rehearse rollback into an isolated directory. Resolve all conflicts and unknowns before proceeding. A drain alone provides neither parity nor remote fencing.
3. On abort, retain the original sources and confirm original authority before reopening. On transfer, fence the old publisher remotely and leave it disabled. The marker also blocks adoption. Keep schedules stopped while explicitly reopening only the intended installation for controlled adoption and verification. Never start two publishers. Recheck the first acknowledged generation before enabling its schedule.

```sh
python3 -B ../pace-governor/maintenance.py resume
python3 -B ../pace-governor/maintenance.py status   # active
```

### Split installation prerequisites

These are future installation steps. Updating this checkout does not change running processes. The split scripts have different paths, settings, owner routes and watcher logic. Preserve those differences.

- Pin the database root to `~/.onco-modal/portfolio` everywhere, with `PORTFOLIO_REPORTS=~/.onco-modal/pace-governor` expanded to an absolute path for the publisher. Install the same maintenance module beside the governor scripts and in the publisher directory. For isolated Python invocations (`-I`), explicitly add the trusted resolved script directory to the import path before importing the module.
- In split `portfolio.py`, `log.py`, `report.py` and logging `pace.py`, call `maintenance.command(DATA_ROOT)` before accessing inputs or opening writable files. Preserve read-only quota mode. Wrap any settings editor's entire read-modify-replace operation in `with maintenance.producer(DATA_ROOT):`. The public settings implementation guards initialization and configuration.
- Port the server startup, refresh and change checks. Apply `@maintenance.producer(DATA_ROOT)` to both regeneration functions and each watcher tick, including compliance state, trigger files and webhook dispatch. Catch `maintenance.Paused` outside the tick and keep polling. Pass `**maintenance.child_options()` from server to report and collector, report to quota, and watcher to quota. Never pass it to external tools. Apply `@maintenance.owner_post(DATA_ROOT)` **outside** the split server's `do_POST` handler for answer append and reset. This returns 503 before its broad exception handler and before reading the old answers. The standalone server has no answer endpoint.
- With old jobs stopped and drained during an authorized installation, replace the scheduled publisher's copied `sync.py`, `gate.py`, `audit.py` and `maintenance.py` together in `~/.portfolio-cloud`. Verify the LaunchAgent interpreter and absolute roots. Preserve its private state. Restart long-lived server and watcher processes with the updated code. Check every schedule, manual entry point and old script copy before relying on the barrier.

The advisory lock cannot block direct SQLite clients, shell redirects, editors, manager agents, file sync, legacy jobs or another machine. Coordinate changes to portfolio settings, milestones, decisions, owner answers, budgets, costs, PRD, notes, batch markers, schedules and generated reports separately. T3, Git, provider sessions, traces, batch outputs and external automations have independent writers. Freeze or separately reconcile any required inputs. Avoid directory replacement while paused. A restored directory has its own lock identity and must remain isolated.

Run `python3 -B ../pace-governor/test_maintenance.py` and the offline preflight tests above with synthetic homes.

## Direct action writes through Convex (opt in)

The default remains local until root-wide activation below. The per-command pilot requires a bound publisher. Use the updated collector and publisher together, on a private machine with an adopted epoch, a verified current head and matching SQLite action history. Use Python with cryptography installed. Run from `cloud` with the same HOME and PORTFOLIO_HOME as the publisher. For a standalone root leave PORTFOLIO_REPORTS unset. Keep a private backup of the sources and ownership journal. Stop older publisher copies before enabling this mode.

Generate a fresh random ID once per decision and retain it privately with the exact arguments until completion. Use a fresh ID even for a deliberately repeated decision. For example, in a disposable installation use

```sh
id=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
python3 ../pace-governor/log.py --convex "$id" --kind policy --ws demo --summary "Example" --reason "Synthetic"
```

A zero exit means the operation finished both projections, or its completion was already recorded in this journal. For an interrupted or offline operation use `python3 ../pace-governor/log.py --replay` to finish the staged intent without entering its fields again. A retry of an explicit ID must use identical fields. An offline invocation can exit before submission. An interrupted invocation can also have committed remotely. Never infer rejection from a timeout. Command arguments remain visible to the local shell and process list. Use single-line text and keep secrets out of the log.

- The CLI serializes cooperating log commands and takes the publisher lock. It saves one encrypted intent in the ownership journal before network access. No clear action fields are added to Convex metadata. The ID becomes the existing ownership operation ID. The encrypted replacement is derived from the authenticated pinned head, preserving archive references. The action row and escaped Changes entry commit together. Other pages, summary counters and local HTML await the next collector refresh.
- The journal pins the exact encrypted request before sending. On retry it replays those same bytes and verifies the remote head and ownership position. Only then does it project the row at the verified SQLite history boundary and atomically replace decisions Markdown against its recorded preimage. The completion record and intent removal share one transaction. Keep the journal across restarts. This does not provide a distributed transaction across both local files. During interruption readers may see partial local progress.
- A pending intent blocks ordinary publication and preflight. If local inputs diverged **before submission**, `python3 sync.py --cancel-unsent "$id"` removes only an intent with no prepared request and no acceptance. Reconcile the sources, regenerate and publish a matching baseline, then start a fresh operation. Once a request has been prepared cancellation fails closed. On ownership conflict or divergent projections preserve the journal and reconcile against verified recovery before any transfer. Never delete a pending journal or retry under a new ID to bypass a conflict.
- After completion regenerate the reports and run ordinary sync to refresh the full verification receipt. A bound snapshot must preserve the accepted action prefix and match changelog title multiplicities. Until the collector catches up, a stale snapshot fails. All participating publishers need this client check because the backend cannot inspect encrypted rows. The pilot assumes one cooperating writer. Keep direct edits, legacy publishers and other action imports out of the projection window.

No new endpoint, table in Convex, reader revision or hosted deployment is required on a deployment already supporting the ownership protocol. An older deployment still needs that protocol and explicit ownership activation. The installed split governor and its publisher require separate adaptation, coordinated rollout and verification. Settings, owner answers, quota, milestones and generated reports remain locally authored. There is one pending action slot.

Run `npm run test:handoff` for the disposable disk-backed rehearsal. It exercises the real log CLI offline, interrupted remote acceptance, restart, both projection boundaries, conflicting retries, retired ownership, stale snapshots, browser Changes and a subsequent successful publication.

### Activate both action writers for one root

This is a public-code adapter. Copying the public collector over a customized Mac installation can discard local behavior. Test the adapter on isolated copies first. Port the shared writer lock, mode check, log CLI and collector import branch together. Use the same code version for every entry point, including the scheduled publisher with its updated `sync.py` and `action_log.py`. Keep the existing maintenance guards. The new collector path needs the same Python dependencies as the publisher.

1. Coordinate a writer stop, preserve private backups of the DB, reports, ownership journal and settings, and verify a rollback copy. Resolve pending work. Confirm the bound publisher and action rows agree with the authenticated head. Review decisions against history before enabling. Keep uncoordinated editors and old jobs stopped during activation.
2. Use absolute paths consistently across all commands and schedules. For a split installation, set `PORTFOLIO_HOME` to the existing directory containing `portfolio.db` and milestones, and `PORTFOLIO_REPORTS` to the distinct directory containing `portfolio.json`, `decisions.md`, budgets and generated reports. Split settings come from JSON. The standalone settings editor refuses split writes. Use the same private publisher HOME on every invocation.
3. With schedules still stopped and the maintenance barrier open for the controlled commands, run from `cloud`:

```sh
python3 ../pace-governor/log.py --enable-convex-actions
python3 ../pace-governor/portfolio.py
```

4. Verify the original history count and bytes, run the ordinary snapshot checks and confirm a new decision in both the authenticated Changes view and refreshed desktop before enabling schedules. Preserve the root's private `.convex-actions` marker and ownership journal together. An interrupted activation with a marker but no checkpoint blocks writes. Retry activation after reconciliation. Do not remove the marker to bypass a failure. For rollback, stop producers, reconcile accepted operations against the latest head and restore a verified matching installation in isolation before returning authority.

**History boundary.** Activation creates no action rows. Each existing timed decision needs a distinct matching row. Tagged lines consume exact direct records first. Untagged lines require full matching note or wake summaries with sufficient occurrences. Historical truncation, collisions, incomplete lines or missing rows require private review against the original sources. Resolve discrepancies explicitly and verify a new baseline before retrying. Text coverage cannot recover original dates or prove which identical historical record produced a line. No heuristic backfill runs. Without activation the old local collector keeps its legacy prefix and length behavior.

**After activation.** Plain log commands generate a fresh operation ID, including intentional repeats. Use explicit `--convex` IDs for callers that retry submissions. The collector and CLI serialize through `.action-log.lock`. The collector recovers a pending action before scanning for new imports. Each complete, untagged `- H:MM AM PT · text` or PM occurrence has a keyed operation identity derived from the exact file prefix through that line. Equal text at two offsets creates two rows. The checkpoint advances with journal completion. Editing or truncating a verified prefix blocks import. Imported lines stay in place and never go through Markdown append. The existing Pacific time-of-day convention infers today or yesterday at staging. Keep lines append-only and coordinate external appenders with the same lock.

**Recovery.** Run `python3 ../pace-governor/log.py --replay` to finish the one encrypted outstanding operation. It reports the recovered ID or that the slot is empty. The next collector run also retries it. A second submission can fail before staging if the slot or publisher is busy. Check the ID and accepted history before resubmitting. A new plain command expresses a new decision. Replaying a direct log preserves complete lines added while offline. Cancelling an unsent import leaves the original source line eligible for the next scan. Never overwrite an ambiguous source or discard a journal. Activated snapshot publication rejects locally added action rows that bypassed the protocol.

Use `python3 -B -m unittest test_imports test_preflight` and `npm run test:handoff` for the history and disk-backed split rehearsals. These use disposable homes, separate DB and report roots, real collector and log processes, a held writer lock, process interruption and backend restarts.

### Review historical decision exceptions

Both preflight and activation default to strict occurrence coverage. If that fails, run this offline command from `cloud` with a private destination outside the checkout and installation.

```sh
python3 -B preflight.py propose --mac "$MAC" --parent "$PRIVATE"
```

Only the split database's actions and the original decisions file supply the proposal. The command refuses outstanding SQLite journals and checks both input files for concurrent changes. It creates a private directory and a `proposal.json` containing locators, hashes and lengths. It does not copy decision text, load publisher credentials, grant approval or change the unmatched count. Keep even the hashes private.

Review the original files in place. Each entry identifies a one-based physical line and decision occurrence, a zero-based half-open byte range including the line ending, the SQLite rowid and its one-based position in rowid order. Compare the entire source line with the entire row, including type, attribution, timing and reason. A matching summary is only a candidate. The only non-exact candidate shape is a source longer than 600 characters paired with exactly the first 600 characters stored by the legacy importer. Independently establish that the omitted suffix belongs to that row. No shorter, fuzzy or general prefix match is eligible. Tagged records and ordinary imports already accounted for cannot be reassigned. Ambiguous, repeated or missing candidates stop proposal creation. Investigate those cases separately.

For an authorized review, preserve the unmodified proposal. The reviewer records a distinct private copy with their identifier in `reviewer`, a UTC `reviewed_at` in `YYYY-MM-DDTHH:MM:SSZ` form and JSON boolean `reviewed` set to true individually for each confirmed binding. If any entry remains uncertain, stop. Keep permissions at 0600 and retain the approved file and its exact SHA-256 digest under separate custody. Obtain the approved digest independently from the reviewer. Computing it from an untrusted file at use time defeats the integrity check. The digest pins bytes and does not authenticate the reviewer.

Pass both `--review-file "$REVIEW"` and `--review-sha256 "$APPROVED_SHA256"` explicitly to each authorized `preflight.py check`, `backup` or `live-check` invocation and later to `log.py --enable-convex-actions` only during a separately authorized activation. Preflight still enforces all other checks. A proposal cannot satisfy the review check even with its own digest. Each use reconstructs the complete mapping from the exact Markdown bytes and ordered SQL history including rowids. Any append, edit, reordering or rowid change invalidates that review. Reconcile and repeat review if the inputs have moved. Do not rewrite history to fit a proposal.

The preflight report and backup manifest record the review digest, source and history fingerprints and occurrence count. Activation retains this audit information in the ownership journal independently of the advancing import cursor. Preserve the reviewed artifact separately. Restoring SQL can assign new rowids and requires fresh verification. The mapping never inserts or rewrites historical records. Include `history_review.py` with the matching publisher modules during a future installation.

Synthetic checks run with `python3 -B -m unittest test_history_review test_imports test_preflight`.
