"""Synthetic packets only. The unchanged publisher writes to an in-memory transport."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.exceptions import InvalidTag
import recover
import restore
import sync

OWNER = "synthetic-recovery-fixture"
HERE = Path(__file__).resolve().parent


def fixture(settings=False):
    streams = [dict(id=f"demo{i}", name=f"Example {i}", priority=i+1) for i in range(16)]
    config = json.dumps(dict(workstreams=streams))
    snapshots = [dict(ts=1700000000+i, ws=w["id"], priority=w["priority"], state="idle", running=0,
                      open_threads=1, run_h24=0.25, run_h7=3.5, commits7=2, done=0, total=8, eta_hours=8.0)
                 for i in range(1051) for w in streams]
    latest = snapshots[-len(streams):]
    view = [dict(row, label=w["name"], group="Idle", policy=None, batch_pending=False)
            for row,w in zip(latest, streams)]
    actions = [dict(ts=1700000000+i//2, kind="policy", ws="demo0", summary=f"Event {i}",
                    reason="Synthetic", dir="hold", by="governor") for i in range(400)]
    samples = [dict(t=1700000000+i, codex=dict(remaining=40+i%20,reset=1701000000))
               for i in range(2503)]
    files = {"history.jsonl":"".join(json.dumps(q)+"\n" for q in samples),
             "prd.json":"{}\n", "budget.json":"{}\r\n",
             "changelog.html":"<html><body><h2>Day</h2>"+"".join(
                 f'<div class="act"><span class="at">Noon</span><div title="{a["summary"]}">Event</div>'
                 '<div class="dim">Example 0 · policy · I decided · Synthetic</div></div>'
                 for a in reversed(actions))+"</body></html>"}
    pages = {n+".html":f"<h1>Verified {n}</h1><table><tr><td>Sample</td></tr></table>"
             for n in ("report","portfolio","schedule")}
    milestones = []
    for w in streams:
        ws = w["id"]
        items = [dict(id=str(i),name=f"Step {i}",status="todo",estHoursLeft=1.0,basis="Example")
                 for i in range(8)]
        updated = "2026-01-01 01:00 AM PT"
        files[f"milestones/{ws}.json"] = json.dumps(dict(workstream=ws,updated=updated,milestones=items))
        milestones.extend(dict(ws=ws,id=m["id"],name=m["name"],status=m["status"],est_hours=1.0,
                               basis=m["basis"],updated=updated) for m in items)
        pages[f"ws-{ws}.html"] = f'<h1>{w["name"]}</h1><p>Corrected report {ws}</p>'
    for name in pages:
        files[name] = f"<html><body>Original {name}</body></html>"
    history = [dict(m,id="retired",removed_ts=1700000001) for m in milestones[::8]]
    rows = dict(actions=actions,snapshots=snapshots,milestones=milestones,milestones_history=history)
    if settings:
        rows["settings"] = [dict(id=1,document=config)]
    else:
        files["portfolio.json"] = config
    return dict(rows=rows,files=files,view=dict(ts=latest[0]["ts"],workstreams=view,milestones=milestones),
                quota=samples[-1],pages=pages)


def publish(state):
    packets = {}
    def transport(request, **kwargs):
        assert urlsplit(request.full_url).hostname == "fixture.invalid"
        block = parse_qs(urlsplit(request.full_url).query).get("block", [""])[0]
        if request.data:
            data = json.loads(request.data)
            packets[block] = {"data":data["data"]} if block else dict(version=data["version"],data=data["data"])
        response = io.BytesIO(json.dumps(packets.get(block)).encode())
        response.status = 200 if not request.data and block in packets else 204
        return response
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        for name,value in dict(site="https://fixture.invalid",owner=OWNER,writer="fixture").items():
            (home/name).write_text(value)
        with patch.object(sync,"ROOT",home), patch.object(sync,"HOME",home), patch.object(sync,"capture",return_value=deepcopy(state)), \
             patch.object(sync.urllib.request,"urlopen",side_effect=transport), redirect_stdout(io.StringIO()):
            sync.sync()
    return packets


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = fixture()
        cls.packets = publish(cls.state)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.packet = restore.unpack(self.packets.get, OWNER)

    def test_split_and_reader(self):
        state, metadata = self.packet
        self.assertTrue(state == self.state)
        self.assertEqual([len(metadata["archive"][k]) for k in restore.BLOCKS], [8,5])
        root = recover.materialize(self.parent, self.packet, "split")
        self.assertEqual(root.stat().st_mode & 0o777,0o700)
        for path in root.rglob("*"):
            self.assertFalse(path.stat().st_mode & 0o077)
        manifest = json.loads((root/"manifest.json").read_bytes())
        self.assertEqual(manifest["absent_tables"],["settings"])
        self.assertEqual(manifest["history_samples"],2503)
        self.assertIn("decisions.md",manifest["not_captured"])
        self.assertFalse((root/"pace-governor/decisions.md").exists())
        self.assertTrue((root/"pace-governor/portfolio.json").exists())
        self.assertTrue((root/"portfolio/milestones/demo0.json").exists())
        recovered = recover.reopen(root)
        self.assertTrue(recovered == self.state)
        self.assertEqual(len(recovered["rows"]["snapshots"]),16816)
        self.assertEqual(len(recovered["rows"]["milestones_history"]),16)
        before = {p:p.read_bytes() for p in root.rglob("*") if p.is_file()}
        second = publish(recovered)
        subprocess.run(["node",str(HERE/"recovery_reader.mjs")],check=True,timeout=60,
                       input=json.dumps([self.packets[""],second[""]]).encode())
        self.assertTrue(before == {p:p.read_bytes() for p in root.rglob("*") if p.is_file()})

    def test_standalone_absences(self):
        state = fixture(settings=True)
        del state["pages"], state["files"]["schedule.html"], state["rows"]["milestones_history"]
        packets = publish(state)
        root = recover.materialize(self.parent,restore.unpack(packets.get, OWNER),"standalone")
        self.assertTrue(recover.reopen(root) == state)
        self.assertFalse((root/"pace-governor").exists())
        manifest = json.loads((root/"manifest.json").read_bytes())
        self.assertEqual(manifest["absent_tables"],["milestones_history"])
        self.assertEqual(manifest["absent_files"],["portfolio.json","schedule.html"])
        self.assertIn("portfolio.html",manifest["absent_page_overrides"])

    def test_read_only_download(self):
        (self.parent/"site").write_text("https://fixture.invalid")
        (self.parent/"owner").write_text(OWNER)
        requests = []
        def transport(request, **kwargs):
            self.assertEqual(request.get_method(),"GET")
            self.assertEqual(request.get_header("Authorization"),"Bearer "+sync.sha("read:"+OWNER))
            block = parse_qs(urlsplit(request.full_url).query).get("block", [""])[0]
            requests.append(block)
            response = io.BytesIO(json.dumps(self.packets[block]).encode())
            response.status = 200
            return response
        with patch.object(restore,"HOME",self.parent), patch.object(restore.urllib.request,"urlopen",side_effect=transport):
            self.assertTrue(restore.download() == self.state)
        self.assertEqual(len(requests),14)
        self.assertEqual(requests[0],"")
        self.assertEqual(set(requests),set(self.packets))

    def test_missing_corrupt_and_substituted(self):
        for blocks in self.packet[1]["archive"].values():
            for replacement in (None, self.packets[blocks[1]]):
                packets = dict(self.packets)
                packets[blocks[0]] = replacement
                with self.assertRaises((ValueError,InvalidTag)):
                    restore.unpack(packets.get,OWNER)
        for name in ("",next(iter(self.packet[1]["archive"]["snapshots"]))):
            data = self.packets[name]["data"]
            packets = dict(self.packets)
            packets[name] = dict(packets[name],data=("A" if data[0]!="A" else "B")+data[1:])
            with self.assertRaises(InvalidTag):
                restore.unpack(packets.get,OWNER)
        self.assertFalse(list(self.parent.iterdir()))

    def test_interruption_retry_and_no_overwrite(self):
        old = self.parent/"portfolio.db"
        old.write_bytes(b"untouched")
        with patch.object(recover,"store",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                recover.materialize(self.parent,self.packet,"split")
        self.assertEqual(list(self.parent.iterdir()),[old])
        # Simulate abrupt process loss after data verification but before the
        # final completion marker. A retry cannot select or modify this tree.
        child = """
import os, sys
from pathlib import Path
import recover
from test_recovery import fixture
original = recover.store
def stop(path,text):
    original(path,text)
    if path.name == ".pending":
        os._exit(73)
recover.store = stop
recover.materialize(Path(sys.argv[1]),(fixture(),{}),"split")
"""
        result = subprocess.run([sys.executable,"-c",child,str(self.parent)],cwd=HERE,timeout=20)
        self.assertEqual(result.returncode,73)
        partial, = self.parent.glob("portfolio-recovery-*")
        pending = (partial/".pending").read_bytes()
        self.assertFalse((partial/"manifest.json").exists())
        roots = [recover.materialize(self.parent,self.packet,"split") for _ in range(2)]
        self.assertNotIn(partial,roots)
        self.assertEqual((partial/".pending").read_bytes(),pending)
        self.assertFalse((partial/"manifest.json").exists())
        self.assertNotEqual(*roots)
        self.assertTrue(all(recover.reopen(root)==self.state for root in roots))
        self.assertEqual(old.read_bytes(),b"untouched")

    def test_reject_bad_paths_and_drift(self):
        for name in ["../escape","/absolute","milestones/../../escape"]:
            state = dict(self.state,files={**self.state["files"],name:"bad"})
            with self.assertRaises(ValueError):
                recover.materialize(self.parent,(state,{}),"split")
        self.packet[0]["rows"]["snapshots"][-1]["running"] = 42
        with self.assertRaises(ValueError):
            recover.materialize(self.parent,self.packet,"split")
        self.assertFalse(list(self.parent.iterdir()))


if __name__ == "__main__":
    unittest.main()
