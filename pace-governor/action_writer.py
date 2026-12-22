"""Cooperating CLI and collector entry points for a single Portfolio root."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import sys

from storage import GOV, ROOT


@contextmanager
def writer():
    with (ROOT / ".action-log.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield os.path.lexists(ROOT / ".convex-actions")


def publish(action):
    path = sys.path[:]
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cloud"))
        import sync
    finally:
        sys.path[:] = path
    if sync.ROOT.resolve() != ROOT or sync.GOV.resolve() != Path(GOV):
        raise RuntimeError("Action writer roots differ")
    previous = os.umask(0o077)
    try:
        return sync.sync(action=action)
    finally:
        os.umask(previous)


def collect(stream):
    while publish(("collect", stream)):
        pass  # Each iteration finishes one durable operation before reading more.
