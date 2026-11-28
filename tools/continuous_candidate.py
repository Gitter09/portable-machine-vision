"""Build an isolated continuous candidate from the verified frozen portable payload.

Exact replacement anchors deliberately fail closed when the archived runtime changes.
The frozen payload and running sessions are never edited.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError('continuous candidate anchor drift: ' + str(path) + ': ' + old[:60])
    path.write_text(text.replace(old, new, 1))


def build_candidate(destination):
    source = ROOT/'deployment/portable-v1'
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError('candidate destination must be new')
    subprocess.run([sys.executable, '-B', str(source/'verify.py')], check=True)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns('host-wheels', '__pycache__'))
    network = destination/'tools/analysis/portable_network.py'
    replace_once(network, "    sock=socket.create_connection((link['board_ip'],22),timeout=15,source_address=(link['receiver_ip'],0))", """    import errno
    try:
        sock=socket.create_connection((link['board_ip'],22),timeout=15,source_address=(link['receiver_ip'],0))
    except OSError as error:
        if sys.platform!='darwin' or error.errno!=errno.EHOSTUNREACH:
            raise
        import paramiko
        # Retain source binding, host-key verification and SSH authentication.
        print('Direct Python SSH socket unreachable; retrying with macOS nc.',flush=True)
        sock=paramiko.ProxyCommand(shlex.join(['/usr/bin/nc','-s',link['receiver_ip'],'-G','8',link['board_ip'],'22']))""")
    guard = ROOT/'runtime/launcher/continuous_guard.py'
    shutil.copyfile(guard, destination/'runtime/launcher/continuous_guard.py')
    worker = destination/'runtime/launcher/latest_frame_stream.py'
    replace_once(worker, 'import argparse,json,os,signal,threading,time', 'import argparse,json,os,signal,threading,time\nfrom continuous_guard import RotatingLog')
    replace_once(worker, "if not 15<=args.seconds<=300:raise ValueError('bounded15..300seconds required')", "if args.seconds != 0:raise ValueError('continuous candidate requires guarded seconds=0')")
    replace_once(worker, "with (args.output/'frames.jsonl').open('w') as log:", "with RotatingLog(args.output/'frames.jsonl') as log:")
    replace_once(worker, 'while time.monotonic()-start<args.seconds and not stopping.is_set():', 'while not stopping.is_set():')
    publisher = destination/'runtime/launcher/coordinate_publisher.py'
    replace_once(publisher, 'import hashlib,json,queue,socket,threading,time', 'import hashlib,json,queue,socket,threading,time\nfrom continuous_guard import RotatingLog')
    replace_once(publisher, "self.log_path.open('w') as log:", 'RotatingLog(self.log_path) as log:')
    receiver = destination/'tools/analysis/browser_coordinate_view.py'
    replace_once(receiver, 'self.gaps=[]', 'self.gaps=collections.deque(maxlen=4096)')
    launcher = destination/'tools/analysis/run_coordinate_browser.py'
    replace_once(launcher, "if not 20<=args.seconds<=300:raise ValueError('bounded20..300s')", "if args.seconds != 0:raise ValueError('continuous candidate requires seconds=0')")
    replace_once(launcher, "'coordinate_publisher.py')", "'coordinate_publisher.py','continuous_guard.py')")
    replace_once(launcher, "['timeout','-k','5s',str(args.seconds+30)+'s','python3','-u',root+'/latest_frame_stream.py'", "['python3','-u',root+'/latest_frame_stream.py'")
    replace_once(launcher, "if cpp_args:cmd='env OMP_WAIT_POLICY=PASSIVE OMP_DYNAMIC=FALSE '+cmd", "cmd=shlex.join(['python3','-u',root+'/continuous_guard.py','--output',root+'/run','--'])+' '+cmd\n    if cpp_args:cmd='env OMP_WAIT_POLICY=PASSIVE OMP_DYNAMIC=FALSE '+cmd")
    replace_once(launcher, "cmd+' > '+root+'/worker.log 2>&1'", "cmd+' > '+root+'/guard.log 2>&1'")
    replace_once(launcher, 'timeout=args.seconds+45)', 'timeout=15)')
    replace_once(launcher, "'state':'running','started_unix':time.time()", "'state':'running','continuous':True,'heartbeat_unix':time.time(),'started_unix':time.time()")
    replace_once(launcher, 'end=time.monotonic()+args.seconds+35', 'next_heartbeat=0.0;progress_started=time.monotonic();last_results=0;progressed=progress_started')
    replace_once(launcher, "if time.monotonic()>end:raise TimeoutError('remote bound exceeded')", """if time.monotonic()>=next_heartbeat:
                if shutil.disk_usage(args.output).free < 2*1024**3:raise RuntimeError('host low disk; stopping continuous worker')
                stats=hub.summary()
                if stats['metadata_results'] != last_results:last_results=stats['metadata_results'];progressed=time.monotonic()
                if time.monotonic()-progressed > (20 if last_results else 120):raise RuntimeError('continuous receiver progress timeout')
                o.channel.sendall(b'heartbeat\\n')
                session['heartbeat_unix']=time.time()
                temporary=args.output/'session.tmp';temporary.write_text(json.dumps(session,indent=2));temporary.replace(args.output/'session.json')
                temporary=args.output/'receiver.tmp';temporary.write_text(json.dumps(hub.summary(),indent=2));temporary.replace(args.output/'receiver.json')
                next_heartbeat=time.monotonic()+2""")
    replace_once(launcher, "('worker.log','run/worker.json'", "('worker.log','guard.json','run/worker.json'")
    # Do not keep the watchdog alive during cleanup: close SSH stdin in addition
    # to the existing exact-worker SIGINT. The guard reaps even a stuck worker.
    replace_once(launcher, "if remote_started and (remote_channel is None or not remote_channel.exit_status_ready()):", "if remote_started and (remote_channel is None or not remote_channel.exit_status_ready()):\n            if remote_channel is not None:remote_channel.shutdown_write()")
    replace_once(launcher, 'deadline=time.monotonic()+5', 'deadline=time.monotonic()+15')
    replace_once(launcher, "for name in ('worker.json','frames.jsonl'):", "for name in ('worker.json','frames.jsonl','published.jsonl'):")
    # Startup uploads are allowed a finite deadline; the heartbeat begins only
    # after the guarded remote process has been launched.
    changed = [worker, publisher, receiver, launcher, destination/'runtime/launcher/continuous_guard.py']
    for path in changed:
        compile(path.read_text(), str(path), 'exec')
    record = {'candidate': 'continuous-v1', 'base_package': 'portable-vision-mac-link-20261116-v1',
              'notice': 'candidate only; not the frozen portable release',
              'changed_sha256': {str(p.relative_to(destination)): hashlib.sha256(p.read_bytes()).hexdigest() for p in changed}}
    (destination/'CONTINUOUS.json').write_text(json.dumps(record, indent=2))
    return destination
