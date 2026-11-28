"""Portable-only lease supervisor and bounded JSONL writer (standard library)."""
import argparse
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import time


class RotatingLog:
    """Keep at most three 8MiB segments, including the current segment."""
    def __init__(self, path, limit=8 * 1024 * 1024, backups=2):
        self.path = Path(path)
        self.limit = limit
        self.backups = backups
        self.file = None
        self.size = 0

    def __enter__(self):
        self.file = self.path.open('w')
        return self

    def write(self, text):
        size = len(text.encode('utf-8'))
        if size > self.limit:
            raise ValueError('log record exceeds segment limit')
        if self.size + size > self.limit:
            self.file.close()
            for index in range(self.backups, 0, -1):
                source = self.path if index == 1 else Path(str(self.path) + '.' + str(index - 1))
                if source.exists():
                    source.replace(str(self.path) + '.' + str(index))
            self.file = self.path.open('w')
            self.size = 0
        self.file.write(text)
        self.size += size

    def flush(self):
        self.file.flush()

    def __exit__(self, *_):
        self.file.close()


def stop_process(child, grace=8):
    """Signal only the process group created by this guard, then reap it."""
    if child.poll() is None:
        try:
            os.killpg(child.pid, signal.SIGINT)
        except ProcessLookupError:
            pass
        try:
            child.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=5)


def supervise(command, output, lease_seconds=15, startup_seconds=120, stale_seconds=20):
    """SSH stdin renews a monotonic lease; EOF, lost host or stalled frames stop it."""
    output = Path(output)
    stop = False

    def requested(signum, frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, requested)
    signal.signal(signal.SIGTERM, requested)
    started = renewed = progressed = time.monotonic()
    last_mtime = None
    reason = 'worker-exited'
    log = RotatingLog(output.parent/'worker.log')
    log.__enter__()
    try:
        environment = dict(os.environ, PORTABLE_GUARDED_WORKER='1')
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, start_new_session=True, env=environment)
    except BaseException:
        log.__exit__()
        raise
    try:
        while child.poll() is None:
            now = time.monotonic()
            if stop:
                reason = 'stop-requested'
                break
            if now - renewed > lease_seconds:
                reason = 'host-lease-expired'
                break
            ready, _, _ = select.select([0, child.stdout], [], [], .2)
            if child.stdout in ready:
                chunk = os.read(child.stdout.fileno(), 4096)
                if chunk:
                    log.write(chunk.decode('utf-8', errors='replace'))
                    log.flush()
            if 0 in ready:
                data = os.read(0, 4096)
                if not data:
                    reason = 'host-disconnected'
                    break
                # Data is a lease pulse only, never parsed as a command.
                renewed = time.monotonic()
            try:
                mtime = (output/'latest.json').stat().st_mtime_ns
            except FileNotFoundError:
                mtime = None
            if mtime is not None and mtime != last_mtime:
                last_mtime = mtime
                progressed = now
            if (last_mtime is None and now - started > startup_seconds) or (last_mtime is not None and now - progressed > stale_seconds):
                reason = 'worker-progress-timeout'
                break
            if shutil.disk_usage(output.parent).free < 512 * 1024 * 1024:
                reason = 'board-low-disk'
                break
    finally:
        stop_process(child)
        child.stdout.close()
        log.__exit__()
        report = {'reason': reason, 'worker_exit': child.returncode, 'elapsed_seconds': time.monotonic() - started}
        (output.parent/'guard.json').write_text(json.dumps(report, indent=2))
    return child.returncode if reason == 'worker-exited' else (0 if reason == 'stop-requested' else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        parser.error('worker command required')
    raise SystemExit(supervise(command, args.output))


if __name__ == '__main__':
    main()
