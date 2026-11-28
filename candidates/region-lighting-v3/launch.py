"""Offline-ready streaming v3 entry point. Live execution requires explicit cutover acknowledgement.

--verify-only takes no lock, opens no sockets and reads no credentials.
Normal execution shares the ACTIVE continuous/renewal ownership lock and never
signals an existing owner. Bounded trial first; --continuous --seconds0 later.
"""
import argparse
from pathlib import Path
import subprocess
import sys

from candidate_preprocessing import load_config
from summit_supervisor import SingleOwner, stop_child
from verify import verify_payload

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def child_command(args):
    command = [sys.executable,'-B',str(HERE/'run_coordinate_browser.py'),
               '--credentials',str(args.credentials.resolve()),
               '--preprocessing-config',str(args.preprocessing_config.resolve()),
               '--output',str(args.output.resolve()),'--confirm-idle-board',
               '--seconds',str(args.seconds),'--headless']
    if args.continuous:
        command += ['--continuous']
    if args.ask_password:
        command += ['--ask-password']
    for key in ('ssh_key','board_host','receiver_host','ssh_user'):
        value = getattr(args,key)
        if value is not None:
            command += ['--'+key.replace('_','-'),str(value)]
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only',action='store_true')
    parser.add_argument('--confirm-idle-board',action='store_true')
    parser.add_argument('--preprocessing-config',type=Path,default=HERE/'site-config.json')
    parser.add_argument('--credentials',type=Path,default=REPO/'config/portable-link.json')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--continuous',action='store_true')
    parser.add_argument('--seconds',type=int,default=60)
    parser.add_argument('--ask-password',action='store_true')
    parser.add_argument('--ssh-key',type=Path)
    parser.add_argument('--board-host')
    parser.add_argument('--receiver-host')
    parser.add_argument('--ssh-user')
    args = parser.parse_args()
    if args.verify_only:
        count = verify_payload()
        load_config(args.preprocessing_config)
        print(f'Offline verification passed: {count} candidate files; no lock/network/credentials accessed.')
        return
    if not args.confirm_idle_board:
        parser.error('LIVE CUTOVER REQUIRED: stop the current owner cleanly, then explicitly use --confirm-idle-board')
    if args.output is None:
        parser.error('--output must name a new candidate session directory')
    if (args.continuous and args.seconds!=0) or (not args.continuous and not 20<=args.seconds<=300):
        parser.error('bounded seconds20..300, or --continuous --seconds 0 required')
    # Lock BEFORE reading credentials or connecting; no takeover of the current owner.
    with SingleOwner(REPO/'local/summit-supervisor.lock') as owner:
        verify_payload()
        load_config(args.preprocessing_config,require_approved=True)
        options = {'start_new_session':True}
        if sys.platform != 'win32':
            options['pass_fds'] = (owner.file.fileno(),)
        else:
            options = {'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP}
        child = subprocess.Popen(child_command(args),**options)
        try:
            code = child.wait()
        except KeyboardInterrupt:
            stop_child(child)
            raise SystemExit(130)
        raise SystemExit(code)


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
