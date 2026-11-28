"""Opt-in uninterrupted portable candidate. No board access with --prepare-only.

Uses the same exclusive host lock as run-summit.py. Stop that supervisor and
confirm board cleanup before starting this candidate. Ctrl+C requests owned cleanup.
"""
import argparse
from contextlib import ExitStack
import datetime
import getpass
import json
from pathlib import Path
import platform
import subprocess
import sys
from tools.continuous_candidate import build_candidate
from tools.summit_supervisor import SingleOwner, private_profile

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT/'config/portable-link.json')
    parser.add_argument('--ask-password', action='store_true')
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    if platform.system() == 'Darwin' and platform.machine() != 'arm64':
        parser.error('native arm64 Python required')
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    candidate = ROOT/'local/continuous-candidates'/stamp
    if args.prepare_only:
        build_candidate(candidate)
        print('Prepared only (board not contacted):', candidate)
        return
    with ExitStack() as stack:
        owner = stack.enter_context(SingleOwner(ROOT/'local/summit-supervisor.lock'))
        settings = json.loads(args.config.expanduser().read_text())
        if args.ask_password:
            password = getpass.getpass('Board SSH password (continuous candidate only): ')
            if not password:
                parser.error('empty password')
            settings.setdefault('board', {})['password'] = password
        board = settings.get('board', {})
        if not board.get('password') and not board.get('key_filename'):
            parser.error('use --ask-password or an existing key profile')
        profile = stack.enter_context(private_profile(settings))
        build_candidate(candidate)
        output = ROOT/'local/runs'/('continuous-'+stamp)
        command = [sys.executable, '-B', str(candidate/'tools/analysis/run_coordinate_browser.py'),
                   '--credentials', str(profile), '--fixture', str(candidate/'release'),
                   '--cpp-library', str(candidate/'native/libportable_input.so'),
                   '--cpp-kernel', 'parallel8', '--track-pose', '--feature-roi',
                   '--headless', '--seconds', '0', '--output', str(output)]
        print('Continuous CANDIDATE; no overall duration; heartbeat loss stops the board.', flush=True)
        print('Evidence:', output, flush=True)
        options = {'pass_fds': (owner.file.fileno(),)} if sys.platform != 'win32' else {}
        child = subprocess.Popen(command, **options)
        try:
            code = child.wait()
        except KeyboardInterrupt:
            print('Waiting for exact-owned worker and lease-guard cleanup...', flush=True)
            try:
                code = child.wait(timeout=35)
            except subprocess.TimeoutExpired:
                # Child no longer renews once terminated; remote guard expires.
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                raise SystemExit('Host cleanup unconfirmed. Wait for the remote lease and inspect board before restart.')
        raise SystemExit(code)


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
