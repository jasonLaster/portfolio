# Portfolio

Portfolio is a local macOS dashboard for workstreams, milestones, agent activity and provider quotas. A Python server renders the pages. An Electron window adds keyboard navigation and deep links. You can also use the dashboard in a browser.

## Run locally

Use Python 3.12 or newer, Node.js 22.12 or newer and npm. The server uses the Python standard library.

```sh
python3 pace-governor/test_app.py
python3 pace-governor/server.py
```

Open http://127.0.0.1:8765 or run the desktop client in another terminal.

```sh
cd portfolio-app
npm ci
npm start
```

Set PORTFOLIO_PORT in both terminals if the port is in use. The app starts empty. It binds to loopback and assumes a trusted local machine. Keep the port private.

## Local configuration

Save a definition outside the checkout, for example in ~/portfolio-input.json. Use unique IDs beginning with a lowercase letter and containing lowercase letters, digits, underscores or hyphens and numeric priorities. Lower numbers rank first. Running work appears first even when a pause is recorded. The sidebar, Overview and Go menu use the configured name.

```json
{
  "workstreams": [
    {"id": "sample", "name": "Example", "priority": 1, "goal": "Try the dashboard"}
  ]
}
```

```sh
python3 pace-governor/storage.py ~/portfolio-input.json
```

Refresh in the app or restart the server. Import replaces the full definition in SQLite. The input file is no longer needed after import. Optional workstream fields include emoji (sidebar icon), groups (T3 group names), titles (title regexes), git (commit subject regex), managers (pairs of label and thread ID), facts (pairs of label and value) and brief (progress text). Top-level env and managerThread enable the T3 manager link. Use trusted inputs only.

State lives under ~/.portfolio by default. Set PORTFOLIO_HOME to an absolute directory to isolate another installation. Use the same setting for every Python command.

- portfolio.db stores definitions, snapshots, milestone projections and the action log.
- milestones/ID.json supplies milestone estimates. Use a milestones array with name, status, estHoursLeft and basis for each item. Completed items use status "done".
- Optional budget.json, portfolio-notes.html and decisions.md supply policy, trusted local notes and decisions. Reports, quota history and logs stay here too. Back up the entire directory.

## Optional live integrations

Set PORTFOLIO_LIVE=1 for the server to read the local T3 state database, provider logs and session histories, and query agy usage when available. This requires a compatible T3 installation. An optional top-level repo path enables Git fetch and commit counts from fork/main. Reports can contain thread names and other private information.

The separate watcher.py is opt-in. It sends trigger details including thread titles to the webhook configured in the data directory's webhook.url. Only run it with a trusted destination. The server does not start the watcher.

## Packaging

Run npm run package in portfolio-app on Apple Silicon to build the unsigned macOS bundle in dist. Start the Python server separately. The icon generation scripts live in iconwork. Git tracks an explicit set of source and asset paths to keep local state out of commits.

## Skills

Agent skills for running the hierarchy live under `skills/`:

- [`skills/portfolio-manager/SKILL.md`](skills/portfolio-manager/SKILL.md) — top-level portfolio manager coordinating workstreams, provider quotas, shared-writer handoffs, and stop rules.
- [`skills/workstream-manager/SKILL.md`](skills/workstream-manager/SKILL.md) — long-lived workstream manager owning a workstream PRD, milestones, bounded worker delegation, and quality gates.

Symlink them into `~/.claude/skills/` or `~/.codex/skills/` (or install with `npx skills add jasonLaster/portfolio`).

## Private phone reader

See [Convex setup and recovery](cloud/README.md) for an optional encrypted read replica of the local dashboard.
