"""Install a copy of the verified publisher as a per-user LaunchAgent."""
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from gate import AUDIT
from sync import HOME, GOV, ROOT

os.umask(0o077)
label = "local.portfolio.publisher"
path = Path.home() / "Library" / "LaunchAgents" / (label + ".plist")
if path.exists():
    sys.exit("Already installed. Unload the existing job and move its plist before replacing.")
receipt = json.loads((HOME / "receipt.json").read_text())
if receipt["site"] != (HOME / "site").read_text() + "/snapshot":
    sys.exit("Verify the target first")
script = HOME / "sync.py"
shutil.copyfile(Path(__file__).with_name("sync.py"), script)
shutil.copyfile(Path(__file__).with_name("gate.py"), HOME / "gate.py")
shutil.copyfile(Path(__file__).with_name("action_log.py"), HOME / "action_log.py")
shutil.copyfile(Path(__file__).with_name("history_review.py"), HOME / "history_review.py")
shutil.copyfile(AUDIT / "audit.py", HOME / "audit.py")
shutil.copyfile(AUDIT / "maintenance.py", HOME / "maintenance.py")
job = dict(Label=label, ProgramArguments=[sys.executable, str(script)], StartInterval=60,
           RunAtLoad=True, EnvironmentVariables=dict(PORTFOLIO_HOME=str(ROOT),
           PORTFOLIO_REPORTS=str(GOV), PORTFOLIO_UNREPORTED=os.getenv("PORTFOLIO_UNREPORTED",""), PORTFOLIO_PORT=os.getenv("PORTFOLIO_PORT","8765")),
           StandardErrorPath=str(HOME / "publisher.err"))
path.parent.mkdir(exist_ok=True)
with path.open("xb") as f:
    plistlib.dump(job, f)
subprocess.run(["launchctl","bootstrap",f"gui/{os.getuid()}",str(path)], check=True)
