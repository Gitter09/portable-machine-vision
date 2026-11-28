"""LATER switchover only: renew isolated candidate sessions with the existing safety policy.

Shares production's supervisor lock. Never run while the presentation owns it.
No autostart, service changes, broad kill commands or frozen payload edits.
"""
import argparse
from contextlib import ExitStack
from functools import partial
import getpass
import json
from pathlib import Path
import sys

from candidate_preprocessing import load_config
from summit_supervisor import SessionSupervisor, SingleOwner, private_profile, run_child
from verify import verify_payload

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def child_command(args, profile):
    command = [sys.executable,'-B',str(HERE/'run_coordinate_browser.py'),
               '--credentials',str(profile),'--preprocessing-config',str(args.preprocessing_config.resolve()),
               '--confirm-idle-board','--seconds',str(args.seconds),'--headless']
    for name in ('ssh_key','board_host','receiver_host','ssh_user'):
        value = getattr(args,name)
        if value is not None:
            command += ['--'+name.replace('_','-'),str(value)]
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True,help='private connection profile; never copied into candidate')
    parser.add_argument('--preprocessing-config',type=Path,required=True)
    parser.add_argument('--confirm-idle-board',action='store_true')
    parser.add_argument('--ask-password',action='store_true')
    parser.add_argument('--ssh-key',type=Path)
    parser.add_argument('--board-host')
    parser.add_argument('--receiver-host')
    parser.add_argument('--ssh-user')
    parser.add_argument('--session-root',type=Path,default=REPO/'local/candidate-runs')
    parser.add_argument('--seconds',type=int,default=300)
    parser.add_argument('--max-sessions',type=int,default=2,help='initial acceptance default2;0 is explicit continuous renewal')
    parser.add_argument('--max-failures',type=int,default=3)
    args = parser.parse_args()
    if not args.confirm_idle_board:
        parser.error('offline candidate: --confirm-idle-board required AFTER planned display shutdown')
    if not 20<=args.seconds<=300 or args.max_sessions<0 or not 1<=args.max_failures<=10:
        parser.error('seconds20..300, nonnegative max-sessions and max-failures1..10 required')
    verify_payload()
    load_config(args.preprocessing_config,require_approved=True)
    profile = args.config.expanduser().resolve()
    settings = json.loads(profile.read_text())
    board = settings.get('board',{})
    key = args.ssh_key or board.get('key_filename')
    if not args.ask_password and not key and not board.get('password'):
        parser.error('use --ask-password or an existing private key/password profile')
    if key and not Path(key).expanduser().is_file():
        parser.error('SSH key file does not exist')
    try:
        with ExitStack() as stack:
            # Same lock as root run-summit.py: candidates cannot bypass presentation ownership.
            owner = stack.enter_context(SingleOwner(REPO/'local/summit-supervisor.lock'))
            if args.ask_password:
                password = getpass.getpass('Board SSH password (candidate sessions only): ')
                if not password:
                    parser.error('empty password refused')
                settings.setdefault('board',{})['password'] = password
                profile = stack.enter_context(private_profile(settings))
            supervisor = SessionSupervisor(child_command(args,profile),args.session_root.resolve(),
                                           args.seconds,args.max_sessions,args.max_failures)
            raise SystemExit(supervisor.run(runner=partial(run_child,lock_fd=owner.file.fileno())))
    except RuntimeError as error:
        parser.exit(1,str(error)+'\n')
    except KeyboardInterrupt:
        parser.exit(130,'Candidate supervision stopped.\n')


if __name__ == '__main__':
    main()
