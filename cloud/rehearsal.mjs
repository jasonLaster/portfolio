// Disposable protocol experiment only. No network, deployment, installation or live inputs.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { createHash, createHmac, createCipheriv, createDecipheriv, randomBytes } from "node:crypto";
import { gzipSync, gunzipSync } from "node:zlib";
import { registerHooks } from "node:module";
import { anyApi } from "convex/server";
import { createInterface } from "node:readline";
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync, rmSync, existsSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { tmpdir } from "node:os";
import { convexTest } from "convex-test";
import schema from "./convex/schema.js";

// Resolve the one generated reference without codegen or a configured deployment.
registerHooks({
  resolve(name, context, next) {
    if (name !== "./_generated/api") return next(name, context);
    const source =
      "export {anyApi as internal} from " + JSON.stringify(import.meta.resolve("convex/server"));
    return { shortCircuit: true, url: "data:text/javascript," + encodeURIComponent(source) };
  },
});
const modules = {
  "./_generated/api.js": async () => ({}),
  "./http.js": () => import("./convex/http.js"),
  "./store.js": () => import("./convex/store.js"),
};

// Fixed public fixtures, deliberately unsuitable for any deployed service.
const owner = "synthetic-only";
const sha = (str) => createHash("sha256").update(str).digest("hex");
const reader = sha("read:" + owner),
  writer = sha("test writer");
const key = Buffer.from(sha("data:" + owner), "hex");
const digest = (raw) => createHmac("sha256", owner).update(raw).digest("hex");
function seal(value) {
  const raw = Buffer.from(JSON.stringify(value)),
    version = digest(raw);
  const iv = randomBytes(12),
    cipher = createCipheriv("aes-256-gcm", key, iv);
  cipher.setAAD(Buffer.from(version));
  const data = Buffer.concat([iv, cipher.update(gzipSync(raw)), cipher.final(), cipher.getAuthTag()]);
  return { version, data: data.toString("base64") };
}
function open({ version, data }) {
  const bytes = Buffer.from(data, "base64");
  const cipher = createDecipheriv("aes-256-gcm", key, bytes.subarray(0, 12));
  cipher.setAAD(Buffer.from(version));
  cipher.setAuthTag(bytes.subarray(-16));
  const raw = gunzipSync(Buffer.concat([cipher.update(bytes.subarray(12, -16)), cipher.final()]));
  assert.equal(digest(raw), version);
  return JSON.parse(raw);
}

function backend(t) {
  const env = { READER_HASH: sha(reader), WRITER_HASH: sha(writer) };
  for (const [name, value] of Object.entries(env)) {
    const old = process.env[name];
    process.env[name] = value;
    t.after(() => {
      if (old === undefined) delete process.env[name];
      else process.env[name] = old;
    });
  }
  const db = convexTest({ schema, modules, transactionLimits: true });
  async function request(body, block = "", token = body ? writer : reader) {
    return db.fetch("/snapshot" + (block ? "?block=" + block : ""), {
      method: body ? "POST" : "GET",
      headers: { Authorization: "Bearer " + token },
      body: body ? JSON.stringify(body) : undefined,
    });
  }
  async function read(version = "") {
    const response = await request(null, version);
    if (response.status === 204) return null;
    assert.equal(response.status, 200);
    const packet = await response.json();
    return version ? open({ ...packet, version }) : packet;
  }
  async function checkpoint() {
    const head = await read();
    if (!head) return null;
    const manifest = open(head);
    const files = await read(manifest.archive);
    assert.ok(files, "missing recovery block");
    return { version: head.version, manifest, files };
  }
  return { request, read, checkpoint, db };
}

const scripts = fileURLToPath(new URL("../pace-governor/", import.meta.url));
const paths = ["portfolio.db", "decisions.md", "milestones/demo.json"];
const tables = ["settings", "snapshots", "milestones", "milestones_history", "actions"];
function rows(dir) {
  const db = new DatabaseSync(join(dir, "portfolio.db"), { readOnly: true });
  try {
    assert.equal(db.prepare("pragma integrity_check").get().integrity_check, "ok");
    return Object.fromEntries(
      tables.map((table) => [
        table,
        db
          .prepare("select * from " + table + " order by rowid")
          .all()
          .map((r) => ({ ...r })),
      ]),
    );
  } finally {
    db.close();
  }
}
function save(dir) {
  return Object.fromEntries(
    paths.filter((p) => existsSync(join(dir, p))).map((p) => [p, readFileSync(join(dir, p), "base64")]),
  );
}
function restore(root, files = {}) {
  const dir = mkdtempSync(join(root, "stage-"));
  mkdirSync(join(dir, "milestones"));
  for (const p of paths) if (files[p]) writeFileSync(join(dir, p), Buffer.from(files[p], "base64"));
  return dir;
}
function run(dir, script, ...args) {
  // Pin the collector's integer-second snapshot key for deterministic retry tests.
  const command =
    script === "portfolio"
      ? [
          "-c",
          [
            "import runpy,sys,time,os",
            "sys.path.insert(0,os.path.dirname(sys.argv[1]))",
            "time.time=lambda:float(sys.argv[2])",
            "runpy.run_path(sys.argv[1],run_name='__main__')",
          ].join(";"),
          join(scripts, "portfolio.py"),
          String(args[0]),
        ]
      : [join(scripts, script + ".py"), ...args];
  execFileSync("python3", ["-B", ...command], {
    cwd: dir,
    env: {
      PATH: process.env.PATH,
      HOME: dir,
      PORTFOLIO_HOME: dir,
      PORTFOLIO_LIVE: "0",
      PYTHONNOUSERSITE: "1",
    },
    timeout: 10000,
    stdio: "pipe",
  });
}
function apply(dir, op) {
  if (op.priority) {
    writeFileSync(
      join(dir, "input.json"),
      JSON.stringify({ workstreams: [{ id: "demo", name: "Example", priority: op.priority }] }),
    );
    run(dir, "storage", "input.json");
  }
  if (op.note)
    writeFileSync(join(dir, "decisions.md"), "- 1:00 AM PT · " + op.note + "\n", { flag: "a" });
  if (op.log) run(dir, "log", "--kind", "policy", "--ws", "demo", "--summary", op.log);
  if (op.ids)
    writeFileSync(
      join(dir, "milestones/demo.json"),
      JSON.stringify({
        workstream: "demo",
        updated: "2026-01-01 01:00 AM PT",
        milestones: op.ids.map((id) => ({ id, name: id, status: "done", estHoursLeft: 0 })),
      }),
    );
  if (op.collect) run(dir, "portfolio", op.collect);
}

// One serialized coordinator. Stage on a copy, then durably record the exact
// encrypted proposal and its original parent before any remote request.
class Coordinator {
  constructor(root, remote) {
    this.root = root;
    this.remote = remote;
    this.db = new DatabaseSync(join(root, "outbox.db"));
    this.db.exec(
      "create table if not exists jobs(id text primary key, intent text, proposal text, ack integer default 0)",
    );
  }
  close() {
    this.db.close();
  }
  stage(id, op, parent) {
    const intent = JSON.stringify(op);
    const prior = this.db.prepare("select * from jobs where id=?").get(id);
    if (prior) {
      if (prior.intent !== intent) throw Error("intent conflict");
      return JSON.parse(prior.proposal);
    }
    if (this.db.prepare("select 1 from jobs where ack=0").get()) throw Error("pending proposal");
    const dir = restore(this.root, parent?.files);
    if (parent) assert.deepEqual(rows(dir), parent.manifest.rows);
    apply(dir, op);
    const block = seal(save(dir));
    const previous = parent?.version ?? "";
    const head = { ...seal({ id, previous, rows: rows(dir), archive: block.version }), previous };
    const proposal = { block, head };
    this.db
      .prepare("insert into jobs(id,intent,proposal) values(?,?,?)")
      .run(id, intent, JSON.stringify(proposal));
    return proposal;
  }
  async drain(fault = "") {
    const job = this.db.prepare("select * from jobs where ack=0").get();
    if (!job) return;
    const { head, block } = JSON.parse(job.proposal);
    if (fault === "offline") throw Error("offline");
    const latest = await this.remote.read();
    if (latest?.version !== head.version) {
      if ((latest?.version ?? "") !== head.previous) throw Error("stale parent");
      assert.equal((await this.remote.request({ data: block.data }, block.version)).status, 204);
      assert.deepEqual(await this.remote.read(block.version), open(block));
      if (fault === "after archive") throw Error(fault);
      const result = await this.remote.request(head);
      if (![204, 409].includes(result.status)) throw Error("publish failed");
      if (fault === "lost reply") throw Error(fault);
    }
    const seen = await this.remote.checkpoint();
    assert.deepEqual(seen, { version: head.version, manifest: open(head), files: open(block) });
    this.db.prepare("update jobs set ack=1 where id=?").run(job.id);
  }
}

test("stage, retry after restart, reject divergence, restore and resume local writes", async (t) => {
  const root = mkdtempSync(join(tmpdir(), "portfolio-rehearsal-"));
  const remote = backend(t);
  let c = new Coordinator(root, remote);
  t.after(() => {
    c.close();
    rmSync(root, { recursive: true, force: true });
  });
  const restart = () => {
    c.close();
    c = new Coordinator(root, remote);
  };
  const seed = { priority: 1, note: "Example decision", ids: ["keep", "retire"], collect: 1700000000 };
  const first = c.stage("initial", seed, null);
  assert.equal((await remote.request(first.head, "", reader)).status, 401);
  assert.equal((await remote.request(null, "", writer)).status, 401);
  await c.drain();
  const before = await remote.checkpoint();
  assert.equal(before.manifest.rows.actions.length, 1);
  assert.equal(before.manifest.rows.snapshots.length, 1);
  assert.equal(before.manifest.rows.milestones.length, 2);
  assert.deepEqual(c.stage("initial", seed, null), first);
  assert.throws(() => c.stage("initial", { priority: 2 }, before), /intent conflict/);

  // A staged log already committed to its private copy when the collector
  // fails on a duplicate milestone. It must never escape into the next job.
  assert.throws(
    () => c.stage("invalid", { log: "Discard", ids: ["keep", "keep"], collect: 1700000060 }, before),
    (e) => e.stderr?.toString().includes("UNIQUE constraint failed"),
  );
  assert.equal(c.db.prepare("select count(*) n from jobs").get().n, 1);
  assert.deepEqual(await remote.checkpoint(), before);
  const update = { priority: 2, log: "Example policy", ids: ["keep"], collect: 1700000060 };
  const proposal = c.stage("update", update, before);
  await assert.rejects(c.drain("offline"), /offline/);
  assert.throws(() => c.stage("another", seed, before), /pending proposal/);
  restart();
  const read = remote.read;
  remote.read = async (version) => (version ? { invalid: true } : read());
  await assert.rejects(c.drain(), { code: "ERR_ASSERTION" });
  remote.read = read;
  assert.deepEqual(await remote.checkpoint(), before);
  await assert.rejects(c.drain("after archive"), /after archive/);
  assert.deepEqual(await remote.checkpoint(), before);
  restart();
  await assert.rejects(c.drain("lost reply"), /lost reply/);
  restart();
  assert.deepEqual(c.stage("update", update, before), proposal);
  await c.drain();
  assert.equal((await remote.request(proposal.head)).status, 409);
  assert.equal((await remote.request(first.head)).status, 409);
  const after = await remote.checkpoint();
  const state = after.manifest.rows;
  assert.equal(JSON.parse(state.settings[0].document).workstreams[0].priority, 2);
  assert.deepEqual(
    state.snapshots.map((r) => r.ts),
    [seed.collect, update.collect],
  );
  assert.deepEqual(state.snapshots[0], before.manifest.rows.snapshots[0]);
  assert.deepEqual(
    state.actions.map((a) => a.summary),
    [seed.note, update.log],
  );
  assert.deepEqual(
    state.milestones.map((m) => m.id),
    ["keep"],
  );
  assert.deepEqual(state.milestones_history, [
    { ...before.manifest.rows.milestones[1], removed_ts: state.snapshots.at(-1).ts },
  ]);
  assert.deepEqual(await remote.read(first.block.version), before.files);
  assert.deepEqual(c.stage("initial", seed, null), first);
  await c.drain();
  assert.deepEqual(await remote.checkpoint(), after);

  // A second proposal built from an old base cannot overwrite the winner.
  const stale = c.stage("stale", { log: "Stale action" }, before);
  await assert.rejects(c.drain(), /stale parent/);
  assert.equal((await remote.request(stale.head)).status, 409);
  assert.deepEqual(await remote.checkpoint(), after);

  // Roll back authority, not data. Keep the losing proposal quarantined.
  const local = restore(root, after.files);
  assert.deepEqual(rows(local), state);
  assert.deepEqual(save(local), after.files);
  assert.equal(readFileSync(join(local, "decisions.md"), "utf8").trim().split("\n").length, 2);
  apply(local, { log: "Local only", collect: 1700000120 });
  assert.deepEqual(
    rows(local).actions.map((a) => a.summary),
    [seed.note, update.log, "Local only"],
  );
  assert.deepEqual(rows(local).milestones_history, state.milestones_history);
  assert.deepEqual(rows(local).snapshots.slice(0, -1), state.snapshots);
  assert.deepEqual(await remote.checkpoint(), after);
});

test("immutable archive collision, chunked CAS and authenticated readback", async (t) => {
  const remote = backend(t);
  const block = seal(["original"]);
  for (const value of [block, seal(["different"])])
    assert.equal((await remote.request({ data: value.data }, block.version)).status, 204);
  assert.deepEqual(await remote.read(block.version), ["original"]);
  const large = { synthetic: randomBytes(700000).toString("base64") };
  const head = { ...seal(large), previous: "" };
  assert.ok(head.data.length > 700000);
  assert.equal((await remote.request(head)).status, 204);
  const saved = await remote.read();
  assert.ok(open(saved).synthetic === large.synthetic);
  assert.throws(() => open({ ...saved, version: sha("other") }));
  const contenders = ["a", "b"].map((id) => ({ ...seal({ id }), previous: head.version }));
  const results = await Promise.all(contenders.map((value) => remote.request(value)));
  assert.deepEqual(results.map((r) => r.status).sort(), [204, 409]);
  assert.equal(
    (await remote.read()).version,
    contenders[results.findIndex((r) => r.status === 204)].version,
  );
});

test("standalone collector retries, missing inputs and explicit retirement", (t) => {
  const root = mkdtempSync(join(tmpdir(), "portfolio-rehearsal-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const local = restore(root);
  const collect = 1700000010;
  apply(local, { priority: 1, ids: ["one", "two"], note: "Import once", collect });
  const baseline = rows(local);
  apply(local, { collect });
  assert.deepEqual(rows(local), baseline);
  rmSync(join(local, "milestones/demo.json"));
  apply(local, { collect: collect + 1 });
  assert.deepEqual(rows(local).milestones, baseline.milestones);
  assert.deepEqual(rows(local).milestones_history, []);
  apply(local, { collect: collect + 2, ids: [] });
  apply(local, { collect: collect + 2, ids: [] });
  const last = rows(local);
  assert.deepEqual(last.milestones, []);
  assert.deepEqual(
    last.milestones_history,
    baseline.milestones.map((m) => ({ ...m, removed_ts: collect + 2 })),
  );
  assert.deepEqual(last.actions, baseline.actions);
  assert.deepEqual(
    last.snapshots.map((r) => r.ts),
    [collect, collect + 1, collect + 2],
  );
});

// Bridge the real Python publisher to convex-test over private pipes. Every
// launch starts a new Python process with only the disposable journal retained.
function machine(root, credential) {
  const home = mkdtempSync(join(root, "machine-"));
  writeFileSync(join(home, "disposable-fixture"), "");
  const dir = join(home, ".portfolio-cloud");
  mkdirSync(dir);
  for (const [file, text] of Object.entries({
    site: "https://fixture.invalid",
    writer,
    owner,
    publisher: credential,
  }))
    writeFileSync(join(dir, file), text);
  return home;
}
async function publishFixture(db, home, revision, { adopt, intercept } = {}) {
  const script = fileURLToPath(new URL("./publisher_fixture.py", import.meta.url));
  const child = spawn(
    "python3",
    ["-B", script, revision, ...(adopt ? [String(adopt.epoch), adopt.version] : [])],
    { cwd: home, env: { PATH: process.env.PATH, HOME: home, PYTHONNOUSERSITE: "1" } },
  );
  const exit = new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("close", (code, signal) => resolve(signal || code));
  });
  child.stderr.resume();
  try {
    for await (const line of createInterface({ input: child.stdout })) {
      const { path, method, headers, body } = JSON.parse(line);
      const send = () => db.fetch(path, { method, headers, ...(body ? { body } : {}) });
      const response = intercept ? await intercept({ path, method, headers, body, send }) : await send();
      if (!response) {
        child.kill("SIGKILL");
        break;
      }
      child.stdin.write(JSON.stringify({ status: response.status, body: await response.text() }) + "\n");
    }
    return await exit;
  } finally {
    if (child.exitCode === null) child.kill();
  }
}
const status = (db) => db.query(anyApi.store.status, {});
const acquire = (db, pos, key) =>
  db.mutation(anyApi.store.takeover, { ...pos, publisherHash: sha(key) });
function post(db, key, pos, body, path = "/snapshot") {
  return db.fetch(path, {
    method: "POST",
    headers: {
      Authorization: "Bearer " + writer,
      "X-Portfolio-Publisher": key,
      "X-Portfolio-Epoch": String(pos.epoch),
      "X-Portfolio-Sequence": String(pos.sequence),
    },
    body: JSON.stringify(body),
  });
}

test("production publisher survives interruption and lost acknowledgements without rebasing", async (t) => {
  const root = mkdtempSync(join(tmpdir(), "portfolio-fencing-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const { db, read, request } = backend(t);
  const a = sha("synthetic A"),
    b = sha("synthetic B"),
    c = sha("synthetic rollback");
  const mac = machine(root, a);
  const empty = await status(db);
  const initial = await acquire(db, empty, a);
  await assert.rejects(acquire(db, empty, b), /Stale takeover/);
  assert.equal(await publishFixture(db, mac, "bind", { adopt: initial }), 0);
  const heads = [];
  const interrupt = async ({ path, method, body, send }) => {
    if (path === "/snapshot" && method === "POST") {
      heads.push(body);
      if (heads.length === 1) return null;
      if (heads.length === 2) {
        assert.equal((await send()).status, 204);
        return null;
      }
    }
    return send();
  };
  for (const revision of ["one", "discarded"]) {
    assert.equal(await publishFixture(db, mac, revision, { intercept: interrupt }), "SIGKILL");
    assert.equal((await status(db)).sequence, heads.length - 1);
  }
  assert.equal(await publishFixture(db, mac, "one", { intercept: interrupt }), 0);
  assert.ok(heads.length === 3 && heads.every((h) => h === heads[0]));
  const accepted = await status(db);
  assert.equal(accepted.sequence, 1);
  const packet = await read();
  const decoded = open(packet);
  assert.equal(decoded.archive.snapshots.length, 8);
  assert.equal(decoded.archive["history.jsonl"].length, 5);
  assert.equal(JSON.parse(decoded.files["prd.json"]).revision, "one");
  assert.equal((await read(decoded.archive.snapshots[0])).length, 2000);
  const original = JSON.parse(heads[0]);
  assert.equal((await post(db, a, initial, { ...original, data: "changed" })).status, 409);
  assert.equal((await post(db, a, accepted, { ...original, previous: accepted.version })).status, 409);
  assert.equal((await request({ ...original, previous: accepted.version })).status, 409);
  assert.equal((await request({ data: "legacy" }, sha("block"))).status, 409);
  assert.equal(await publishFixture(db, mac, "older"), 42);

  // The old machine has already passed its preflight. Transfer ownership
  // between capture and its fresh GET, keeping the head version unchanged.
  let next;
  const transfer = async ({ method, path, send }) => {
    if (!next && method === "GET" && path === "/snapshot") next = await acquire(db, accepted, b);
    return send();
  };
  assert.equal(await publishFixture(db, mac, "stale", { intercept: transfer }), 109);
  assert.deepEqual(await status(db), next);
  assert.equal(
    (await post(db, a, next, { data: "bad" }, "/snapshot?block=" + sha("stale"))).status,
    409,
  );
  assert.equal((await post(db, a, initial, original)).status, 409);
  const other = machine(root, b);
  assert.equal(await publishFixture(db, other, "bind", { adopt: next }), 0);
  assert.equal(await publishFixture(db, other, "two"), 0);
  assert.equal(await publishFixture(db, mac, "still stale"), 109);
  const second = await status(db);
  assert.equal(second.sequence, 1);
  assert.equal(JSON.parse(open(await read()).files["prd.json"]).revision, "two");
  await assert.rejects(acquire(db, second, a), /fresh publisher/);

  // Return authority to the first host under a new epoch and fresh key.
  // Keep its unresolved outbox for review instead of replaying it as current.
  const rollback = await acquire(db, second, c);
  assert.equal(rollback.version, second.version);
  const restored = machine(root, c);
  assert.equal(await publishFixture(db, restored, "bind", { adopt: rollback }), 0);
  assert.equal(await publishFixture(db, restored, "two"), 0);
  assert.deepEqual(await status(db), rollback);
  assert.equal(await publishFixture(db, other, "revoked"), 109);
  assert.equal(await publishFixture(db, restored, "three"), 0);
  assert.equal((await status(db)).epoch, 3);
  assert.equal((await status(db)).sequence, 1);
});

test("concurrent publishers, duplicate operation receipts and ABA protection", async (t) => {
  const { db, read } = backend(t);
  const key = sha("synthetic concurrent");
  const start = await acquire(db, await status(db), key);
  const make = (value, previous, id) => ({ ...seal({ value }), previous, operation: sha(id) });
  const initial = make("A", "", "seed");
  const duplicates = await Promise.all([post(db, key, start, initial), post(db, key, start, initial)]);
  assert.deepEqual(
    duplicates.map((r) => r.status),
    [204, 204],
  );
  const pos = await status(db);
  assert.equal(pos.sequence, 1);
  const contenders = ["B", "C"].map((x) => make(x, pos.version, x));
  const results = await Promise.all(contenders.map((h) => post(db, key, pos, h)));
  assert.deepEqual(results.map((r) => r.status).sort(), [204, 409]);
  const winner = await status(db);
  assert.equal(winner.sequence, 2);
  assert.equal((await post(db, key, start, initial)).status, 204);
  assert.deepEqual(await status(db), winner);
  assert.equal((await post(db, key, winner, make("A", winner.version, "back"))).status, 204);
  assert.equal((await read()).version, pos.version);
  assert.equal((await post(db, key, pos, make("stale", pos.version, "late"))).status, 409);
  assert.equal((await status(db)).sequence, 3);
});

test(
  "two Python publishers sharing a copied binding cannot silently rebase",
  { timeout: 20000 },
  async (t) => {
    const root = mkdtempSync(join(tmpdir(), "portfolio-clones-"));
    t.after(() => rmSync(root, { recursive: true, force: true }));
    const { db, read } = backend(t);
    const key = sha("copied fixture");
    const pos = await acquire(db, await status(db), key);
    const homes = [machine(root, key), machine(root, key)];
    for (const home of homes) assert.equal(await publishFixture(db, home, "bind", { adopt: pos }), 0);
    // Force both publishers past capture and archive readback before either CAS.
    let arrivals = 0,
      release;
    const ready = new Promise((resolve) => {
      release = resolve;
    });
    const barrier = async ({ path, method, send }) => {
      if (path === "/snapshot" && method === "POST") {
        if (++arrivals === 2) release();
        await ready;
      }
      return send();
    };
    const results = await Promise.all(
      homes.map((home, i) => publishFixture(db, home, "job" + i, { intercept: barrier })),
    );
    assert.equal(arrivals, 2);
    assert.deepEqual([...results].sort(), [0, 109]);
    const winning = await status(db);
    assert.equal(winning.sequence, 1);
    assert.equal(JSON.parse(open(await read()).files["prd.json"]).revision, "job" + results.indexOf(0));
    assert.equal(await publishFixture(db, homes[results.indexOf(109)], "retry"), 109);
    assert.deepEqual(await status(db), winning);
  },
);
