#!/bin/sh
# new-round.sh <round-dir> [app-css-dir]: make the folders and a starter page that carries the app's current CSS.
set -eu
here=$(cd "$(dirname "$0")" && pwd); round=$1; css=${2:-$HOME/.onco-modal/pace-governor}
mkdir -p "$round/shots" "$round/rec"
python3 -I - "$here/starter.html" "$css" "$round/starter.html" <<'P'
import sys, pathlib
page, css, out = map(pathlib.Path, sys.argv[1:])
text = "".join((css / name).read_text() for name in ("frame.css", "report.css"))
parts = (page.parent / "parts.css").read_text()
out.write_text(page.read_text().replace("/*APP CSS*/", text).replace("/*PARTS CSS*/", parts))
P
cp "$here/KIT.md" "$here/PRINCIPLES.md" "$here/shoot.cjs" "$round/"
echo "$round/starter.html"
