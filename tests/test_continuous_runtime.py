"""Continuous candidate safety checks with disposable processes; no board access."""
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

from runtime.launcher.continuous_guard import RotatingLog, stop_process
from tools.continuous_candidate import build_candidate, replace_once
from tools.summit_supervisor import SingleOwner

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('continuous_dashboard', ROOT/'frontend/serve.py')
dashboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboard)


def test_rotating_log_bounds_and_preserves_complete_records(tmp_path):
    path = tmp_path/'frames.jsonl'
    with RotatingLog(path, limit=100, backups=2) as log:
        for i in range(100):
            log.write(json.dumps({'sequence': i})+'\n')
            log.flush()
    files = list(tmp_path.iterdir())
    assert len(files) == 3
    assert all(p.stat().st_size <= 100 for p in files)
    assert json.loads(path.read_text().splitlines()[-1])['sequence'] == 99
    for file in files:
        for line in file.read_text().splitlines():
            assert 'sequence' in json.loads(line)


def test_rotating_log_rejects_oversized_record(tmp_path):
    with RotatingLog(tmp_path/'log', limit=10) as log:
        with pytest.raises(ValueError):
            log.write('x'*11)


def test_anchor_drift_fails_closed(tmp_path):
    path = tmp_path/'script.py'
    path.write_text('unchanged')
    with pytest.raises(ValueError, match='anchor drift'):
        replace_once(path, 'not present', 'unsafe')
    assert path.read_text() == 'unchanged'


def test_continuous_discovery_uses_fresh_heartbeat_not_start(tmp_path):
    folder = tmp_path/'continuous-one'
    folder.mkdir()
    values = {'continuous': True, 'state': 'running', 'started_unix': time.time()-86400,
              'heartbeat_unix': time.time(), 'panel_url': 'http://127.0.0.1:54321/'}
    path = folder/'session.json'
    path.write_text(json.dumps(values))
    locator = dashboard.ReceiverLocator(session_root=tmp_path)
    target = locator.discover()
    assert target[0] == 54321
    values['heartbeat_unix'] = time.time()-16
    path.write_text(json.dumps(values))
    assert locator.discover() is None
    values['heartbeat_unix'] = time.time()+60
    path.write_text(json.dumps(values))
    assert locator.discover() is None
    del values['heartbeat_unix']
    path.write_text(json.dumps(values))
    assert locator.discover() is None


@pytest.mark.skipif(os.name != 'posix', reason='board lease supervisor is POSIX')
def test_heartbeat_keeps_same_worker_alive_until_explicit_stop(tmp_path):
    output = tmp_path/'run'
    output.mkdir()
    worker = 'import time\nwhile True: time.sleep(.01)'
    code = ('from runtime.launcher.continuous_guard import supervise\n'
            f'raise SystemExit(supervise({[sys.executable, "-c", worker]!r}, {str(output)!r}, '
            'lease_seconds=.4, startup_seconds=10))')
    guard = subprocess.Popen([sys.executable, '-c', code], cwd=ROOT, stdin=subprocess.PIPE)
    try:
        for _ in range(12):
            guard.stdin.write(b'heartbeat\n')
            guard.stdin.flush()
            time.sleep(.1)
            assert guard.poll() is None
        guard.send_signal(signal.SIGINT)
        assert guard.wait(timeout=5) == 0
        report = json.loads((tmp_path/'guard.json').read_text())
        assert report['elapsed_seconds'] > 1
        assert report['reason'] == 'stop-requested'
    finally:
        guard.stdin.close()
        if guard.poll() is None:
            guard.kill()
            guard.wait()


def test_continuous_and_renewal_share_owner_lock(tmp_path, monkeypatch):
    entry_spec = importlib.util.spec_from_file_location('continuous_entry', ROOT/'run-continuous.py')
    entry = importlib.util.module_from_spec(entry_spec)
    entry_spec.loader.exec_module(entry)
    monkeypatch.setattr(entry, 'ROOT', tmp_path)
    monkeypatch.setattr(sys, 'argv', ['run-continuous.py', '--ask-password'])
    # The actual entry point must reject ownership before credentials or copying.
    with SingleOwner(tmp_path/'local/summit-supervisor.lock'):
        with pytest.raises(RuntimeError, match='Another summit supervisor'):
            entry.main()
    assert not (tmp_path/'local/continuous-candidates').exists()


def test_candidate_isolated_and_compiles(tmp_path):
    destination = build_candidate(tmp_path/'candidate')
    report = json.loads((destination/'CONTINUOUS.json').read_text())
    assert len(report['changed_sha256']) == 5
    launcher = (destination/'tools/analysis/run_coordinate_browser.py').read_text()
    assert 'continuous_guard.py' in launcher
    assert "o.channel.sendall(b'heartbeat\\n')" in launcher
    assert "remote_channel.shutdown_write()" in launcher
    assert 'remote bound exceeded' not in launcher
    assert 'continuous receiver progress timeout' in launcher
    assert 'seconds+30' not in launcher
    receiver = (destination/'tools/analysis/browser_coordinate_view.py').read_text()
    assert 'deque(maxlen=4096)' in receiver
    worker = (destination/'runtime/launcher/latest_frame_stream.py').read_text()
    assert 'while not stopping.is_set():' in worker
    assert 'RotatingLog' in worker
    assert 'bounded15..300seconds required' in (ROOT/'deployment/portable-v1/runtime/launcher/latest_frame_stream.py').read_text()
    with pytest.raises(ValueError, match='must be new'):
        build_candidate(destination)


@pytest.mark.skipif(os.name != 'posix', reason='board process-group cleanup is POSIX')
def test_stuck_owned_process_is_force_reaped(tmp_path):
    ready = tmp_path/'ready'
    code = ('import signal,time\nfrom pathlib import Path\n'
            'signal.signal(signal.SIGINT,signal.SIG_IGN)\n'
            f'Path({str(ready)!r}).touch()\nwhile True: time.sleep(.01)')
    child = subprocess.Popen([sys.executable, '-c', code], start_new_session=True)
    try:
        deadline = time.monotonic()+5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        assert ready.exists()
        stop_process(child, grace=.1)
        assert child.returncode == -signal.SIGKILL
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()


@pytest.mark.skipif(os.name != 'posix', reason='board lease supervisor is Linux/POSIX')
@pytest.mark.parametrize('failure', ['eof', 'lease', 'stalled', 'startup', 'signal'])
def test_guard_reaps_owned_worker_on_failure(tmp_path, failure):
    worker = tmp_path/'fake.py'
    pidfile = tmp_path/'pid'
    worker.write_text('import os,signal,time\nfrom pathlib import Path\n'
                      f'Path({str(pidfile)!r}).write_text(str(os.getpid()))\n'
                      'signal.signal(signal.SIGINT, lambda *_: exit(0))\nwhile True: time.sleep(.05)\n')
    output = tmp_path/'run'
    output.mkdir()
    if failure == 'stalled':
        (output/'latest.json').write_text('{}')
    lease = .5 if failure == 'lease' else 5
    startup = .5 if failure == 'startup' else 5
    code = ('from runtime.launcher.continuous_guard import supervise\n'
            f'raise SystemExit(supervise({[sys.executable, str(worker)]!r}, {str(output)!r}, '
            f'lease_seconds={lease}, startup_seconds={startup}, stale_seconds=.5))')
    proc = subprocess.Popen([sys.executable, '-c', code], cwd=ROOT, stdin=subprocess.PIPE)
    try:
        deadline = time.monotonic()+5
        while not pidfile.exists() and time.monotonic() < deadline:
            time.sleep(.02)
        assert pidfile.exists()
        if failure == 'eof':
            proc.stdin.close()
        elif failure == 'signal':
            proc.send_signal(signal.SIGINT)
        proc.wait(timeout=7)
        report = json.loads((tmp_path/'guard.json').read_text())
        expected = {'eof':'host-disconnected', 'lease':'host-lease-expired',
                    'stalled':'worker-progress-timeout', 'startup':'worker-progress-timeout',
                    'signal':'stop-requested'}[failure]
        assert report['reason'] == expected
        assert report['worker_exit'] == 0
        with pytest.raises(ProcessLookupError):
            os.kill(int(pidfile.read_text()), 0)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
