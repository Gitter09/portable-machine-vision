"""Pure command planning and host lease checks for the isolated v2 candidate."""
import json
import shlex
import shutil
import time


def remote_command(root, args, cpp_args):
    worker = ['python3','-u',root+'/latest_frame_stream.py','--release',root+'/release',
              '--output',root+'/run','--rtsp',args.rtsp,'--seconds',str(args.seconds),
              '--host',args.receiver_host,'--port',str(args.port),
              '--preprocessing-config',root+'/preprocessing-config.json',
              '--optimized','--fast-transforms','--coordinates-only','--track-pose','--feature-roi']
    if args.continuous:
        worker += ['--continuous']
        prefix = ['python3','-u',root+'/continuous_guard.py','--output',root+'/run','--']
    else:
        prefix = ['timeout','-k','5s',str(args.seconds+30)+'s']
    command = prefix + worker + cpp_args
    if cpp_args:
        command = ['env','OMP_WAIT_POLICY=PASSIVE','OMP_DYNAMIC=FALSE'] + command
    return shlex.join(command)


def atomic_report(path, report):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(report,indent=2,allow_nan=False))
    temporary.replace(path)


class HostLease:
    """Same2s heartbeat /120s startup /20s progress /2GiB disk policy as active continuous mode."""
    def __init__(self, started):
        self.next_heartbeat = 0.
        self.last_results = 0
        self.progressed = started

    def pulse(self, now, channel, stats, session, output, free_bytes=None):
        if now < self.next_heartbeat:
            return False
        free = shutil.disk_usage(output).free if free_bytes is None else free_bytes
        if free < 2*1024**3:
            raise RuntimeError('host low disk; stopping continuous worker')
        results = stats['metadata_results']
        if results != self.last_results:
            self.last_results = results
            self.progressed = now
        deadline = 20 if self.last_results else 120
        if now-self.progressed > deadline:
            raise RuntimeError('continuous receiver progress timeout')
        channel.sendall(b'heartbeat\n')
        session['heartbeat_unix'] = time.time()
        atomic_report(output/'session.json',session)
        atomic_report(output/'receiver.json',stats)
        self.next_heartbeat = now+2
        return True
