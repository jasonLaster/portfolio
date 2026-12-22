"""Cooperative maintenance for one existing, local Portfolio data directory."""
import argparse
import atexit
from contextlib import contextmanager
import fcntl
from functools import wraps
import os
from pathlib import Path
import threading
import time

MARKER = ".portfolio-paused"
CONTROL = ".portfolio-control"
INHERITED = "PORTFOLIO_JOB_FD"
_local = threading.local()


class Paused(OSError):
    pass


def paused(root):
    try:
        (Path(root) / MARKER).lstat()
    except FileNotFoundError:
        return False
    return True


def acquire(fd, kind):
    try:
        fcntl.flock(fd, kind | fcntl.LOCK_NB)
    except BlockingIOError:
        raise Paused("Portfolio maintenance in progress") from None


@contextmanager
def producer(root):
    """Share a directory lock without creating any files in normal operation."""
    root = Path(root).resolve(strict=True)
    previous = getattr(_local, "job", None)
    if previous:
        if previous[0] != root:
            raise Paused("Nested Portfolio roots differ")
        yield
        return
    inherited = os.environ.get(INHERITED)
    if inherited is None and paused(root):
        raise Paused("Portfolio is paused for maintenance")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY) if inherited is None else os.dup(int(inherited))
    try:
        if not os.path.samestat(os.fstat(fd), root.stat()):
            raise Paused("Inherited job does not match Portfolio root")
        acquire(fd, fcntl.LOCK_SH)
        # Only an admitted parent passes its open file description. Never
        # unlock explicitly: the kernel releases it when the last copy closes.
        if inherited is None and paused(root):
            raise Paused("Portfolio is paused for maintenance")
        _local.job = (root, fd)
        yield
    finally:
        _local.job = previous
        os.close(fd)


def child_options():
    """For trusted, synchronous Portfolio children only, never external tools."""
    _, fd = _local.job
    return dict(pass_fds=(fd,), env={**os.environ, INHERITED: str(fd)})


def owner_post(root):
    """Guard the split server's complete owner write, including reset reads."""
    def decorate(handler):
        @wraps(handler)
        def guarded(request, *args, **kwargs):
            try:
                with producer(root):
                    return handler(request, *args, **kwargs)
            except Paused:
                request.close_connection = True  # Request body is still unread.
                return request.send(503, "Portfolio maintenance", "text/plain")
        return guarded
    return decorate


def command(root):
    """For one-shot scripts whose work runs at module scope."""
    lease = producer(root)
    try:
        lease.__enter__()
    except Paused as error:
        raise SystemExit(str(error)) from None
    atexit.register(lease.__exit__, None, None, None)


def control(root, action, timeout=30):
    root = Path(root).resolve(strict=True)
    marker = root / MARKER
    if action == "status" and not paused(root):
        return "active"
    # This stable inode serializes controllers. A controller crash never
    # removes the marker. Producers continue to refuse admission after restart.
    admin = os.open(root / CONTROL, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            acquire(admin, fcntl.LOCK_EX)
        except Paused:
            if action == "status":
                return "draining"
            raise
        if action == "pause":
            if not paused(root):
                marker.mkdir(mode=0o700)
        elif not paused(root):
            return "active"
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            deadline = time.monotonic() + timeout
            while True:
                try:
                    acquire(fd, fcntl.LOCK_EX)
                    break
                except Paused:
                    if action == "status":
                        return "draining"
                    if action != "pause" or time.monotonic() >= deadline:
                        raise Paused("Still draining. Admission remains closed.") from None
                    time.sleep(.05)
            if action == "resume":
                marker.rmdir()
                return "active"
            return "paused"
        finally:
            os.close(fd)
    finally:
        os.close(admin)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["pause","status","resume"])
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    try:
        print(control(Path(os.environ.get("PORTFOLIO_HOME","~/.portfolio")).expanduser(),
                      args.action,args.timeout))
    except OSError as exc:
        raise SystemExit(str(exc)) from None
