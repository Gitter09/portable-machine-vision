"""Offline site/continuous integration; never opens the board or active receiver."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'candidates/region-lighting-v2'
CAPTURE=ROOT/'local/lighting-capture-20261117-063303'


def module(name, filename):
    sys.path.insert(0,str(CANDIDATE))
    try:
        spec=importlib.util.spec_from_file_location(name,CANDIDATE/filename)
        value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
        return value
    finally:
        sys.path.remove(str(CANDIDATE))


lifecycle=module('offline_candidate_lifecycle','candidate_lifecycle.py')
preprocessing=module('offline_site_preprocessing','candidate_preprocessing.py')


def test_command_modes_keep_region_and_numerical_flags():
    args=SimpleNamespace(rtsp='rtsp://example/saved-contract',receiver_host='192.168.1.50',
                         port=5110,seconds=60,continuous=False)
    bounded=lifecycle.remote_command('/media/nvme/example',args,[])
    assert bounded.startswith('timeout -k 5s 90s python3')
    assert '--preprocessing-config /media/nvme/example/preprocessing-config.json' in bounded
    args.continuous=True;args.seconds=0
    continuous=lifecycle.remote_command('/media/nvme/example',args,['--cpp-library','/media/nvme/example/lib.so'])
    assert 'continuous_guard.py' in continuous and '--continuous' in continuous
    assert 'timeout -k' not in continuous and '--seconds 0' in continuous
    assert 'OMP_WAIT_POLICY=PASSIVE' in continuous and '--feature-roi' in continuous


class Channel:
    def __init__(self):self.pulses=[]
    def sendall(self,data):self.pulses.append(data)


def test_host_lease_progress_counts_unknown_not_model_calls(tmp_path):
    lease=lifecycle.HostLease(0.);channel=Channel();session={'state':'running','continuous':True}
    stats={'metadata_results':1,'board_metrics':{'model_calls':0}}
    assert lease.pulse(1.,channel,stats,session,tmp_path,free_bytes=3*1024**3)
    assert not lease.pulse(2.,channel,stats,session,tmp_path,free_bytes=3*1024**3)
    stats['metadata_results']=2
    assert lease.pulse(19.,channel,stats,session,tmp_path,free_bytes=3*1024**3)
    assert channel.pulses==[b'heartbeat\n',b'heartbeat\n']
    assert json.loads((tmp_path/'session.json').read_text())['heartbeat_unix']>0
    assert not list(tmp_path.glob('*.tmp'))


@pytest.mark.parametrize('now,results,free,reason',[
    (121.,0,3*1024**3,'progress timeout'),
    (1.,1,100,'low disk'),
])
def test_host_lease_stops_on_resource_or_startup_failure(tmp_path,now,results,free,reason):
    lease=lifecycle.HostLease(0.);channel=Channel()
    with pytest.raises(RuntimeError,match=reason):
        lease.pulse(now,channel,{'metadata_results':results},{},tmp_path,free_bytes=free)
    assert not channel.pulses


def test_host_lease_stalls_after_first_progress(tmp_path):
    lease=lifecycle.HostLease(0.);channel=Channel();stats={'metadata_results':1}
    lease.pulse(1.,channel,stats,{},tmp_path,free_bytes=3*1024**3)
    with pytest.raises(RuntimeError,match='progress timeout'):
        lease.pulse(22.,channel,stats,{},tmp_path,free_bytes=3*1024**3)


def test_launch_ownership_refuses_before_verification_or_credentials(tmp_path,monkeypatch):
    launch=module('offline_site_launch','launch.py')
    monkeypatch.setattr(launch,'REPO',tmp_path)
    monkeypatch.setattr(launch,'verify_payload',lambda:pytest.fail('must not verify or launch while owned'))
    monkeypatch.setattr(sys,'argv',['launch.py','--confirm-idle-board','--output',str(tmp_path/'run')])
    with launch.SingleOwner(tmp_path/'local/summit-supervisor.lock'):
        with pytest.raises(RuntimeError,match='Another summit supervisor'):
            launch.main()
    assert not (tmp_path/'run').exists()


def test_live_launch_needs_explicit_acknowledgement(tmp_path):
    result=subprocess.run([sys.executable,'-B',str(CANDIDATE/'launch.py'),'--output',str(tmp_path/'must-not-create')],
                          capture_output=True,text=True)
    assert result.returncode==2 and 'LIVE CUTOVER REQUIRED' in result.stderr
    assert not (tmp_path/'must-not-create').exists()


@pytest.mark.parametrize('continuous',[False,True])
def test_real_region_worker_wiring_in_bounded_and_continuous_modes(tmp_path,monkeypatch,continuous):
    # Reuse the existing mocked-Gst/MLA harness, not a duplicate implementation.
    import test_region_lighting_candidate as existing
    monkeypatch.setattr(existing,'CANDIDATE',CANDIDATE)
    config=preprocessing.load_config(CANDIDATE/'config.example.json')
    existing.test_worker_integration_skips_noneligible_frames(tmp_path,monkeypatch,config,continuous=continuous)


def synthetic_image():
    image=np.full((720,1280,3),190,np.uint8)
    cv2.rectangle(image,(650,130),(830,190),(180,50,20),-1)
    for x in range(660,820,15):cv2.rectangle(image,(x,145),(x+5,170),(220,220,220),-1)
    return image


def test_synthetic_temporal_flow_with_selected_site_geometry():
    config=preprocessing.load_config(CANDIDATE/'site-config.json')
    processor=preprocessing.RegionPreprocessor(config)
    image=synthetic_image()
    first,_=processor.update(image,1.)
    assert first['status']=='entering_region'
    found,pose=processor.update(image,1.+1/30)
    assert found['status']=='located'
    original=np.asarray(found['seed_quad'])
    for shift in range(1,5):
        moved=cv2.warpAffine(image,np.float32([[1,0,shift],[0,1,0]]),(1280,720),borderValue=(190,190,190))
        found,pose=processor.update(moved,1.+(shift+1)/30)
        assert found['status']=='located' and pose['source']=='tracked'
        assert np.allclose(np.asarray(found['seed_quad'])-original,[shift,0],atol=.4)


def test_one_hz_samples_cannot_prove_live_entry_or_tracking():
    config=preprocessing.load_config(CANDIDATE/'site-config.json')
    processor=preprocessing.RegionPreprocessor(config)
    for now in (1.,2.,3.):
        found,_=processor.update(synthetic_image(),now)
        assert found['status']=='entering_region' and not processor.active


def test_numerical_kernels_are_unchanged_from_sealed_v1():
    for name in ('fast_crop_inference.py','fused_input.py','fused_input.cpp','pcb_pose_tracker.py'):
        assert (CANDIDATE/name).read_bytes()==(ROOT/'candidates/region-lighting-v1'/name).read_bytes()


def test_candidate_dashboard_discovers_continuous_heartbeat(tmp_path):
    dashboard=module('offline_site_dashboard','frontend/serve.py')
    folder=tmp_path/'site';folder.mkdir()
    record={'continuous':True,'state':'running','started_unix':time.time()-86400,
            'heartbeat_unix':time.time(),'panel_url':'http://127.0.0.1:54321/'}
    (folder/'session.json').write_text(json.dumps(record))
    locator=dashboard.ReceiverLocator(session_root=tmp_path)
    assert locator.discover()[0]==54321
    record['heartbeat_unix']-=16
    (folder/'session.json').write_text(json.dumps(record))
    assert locator.discover() is None
    source=(CANDIDATE/'frontend/serve.py').read_text()
    assert 'default=8090' in source and 'local/candidate-runs' in source


@pytest.mark.skipif(not CAPTURE.exists(),reason='private saved site images are local-only')
def test_source_hashes_and_selected_region_static_coverage():
    study=module('offline_site_study','site_study.py')
    rows=study.read_capture(CAPTURE)
    config=preprocessing.load_config(CANDIDATE/'site-config.json')
    config['region']['entry_frames']=1
    found=[study.eligible(config,row['image'])[0] for row in rows]
    assert len(rows)==43 and sum(f['status']=='located' for f in found)==21
    assert all(preprocessing.contains(f['crop_quad'],config['region']['entry_xyxy'])
               for f in found if f['status']=='located')
    assert config['lighting']=={'scope':'off','gains_bgr':[1.,1.,1.]}
    assert config['approved_for_trial']
    assert 'controlled trial only' in config['offline_review']['status']


def test_candidate_http_bridge_preserves_board_metrics_without_live_receiver():
    import http.server
    import threading
    import urllib.request
    dashboard=module('offline_site_http_dashboard','frontend/serve.py')
    class Fixture(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            payload={'state':'matched','crop_status':'outside_region','detections':[],
                     'metrics':{'model_calls':5,'model_calls_per_second':2.5},
                     'received_unix':time.time(),'sequence':12}
            data=json.dumps(payload).encode()
            self.send_response(200);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    receiver=http.server.ThreadingHTTPServer(('127.0.0.1',0),Fixture)
    bridge=dashboard.DashboardServer(('127.0.0.1',0),dashboard.ReceiverLocator(port=receiver.server_port))
    threads=[threading.Thread(target=s.serve_forever,daemon=True) for s in (receiver,bridge)]
    for thread in threads:thread.start()
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{bridge.server_port}/bridge/inspection.json',timeout=2) as response:
            payload=json.load(response)
        assert payload['metrics']['model_calls_per_second']==2.5
        assert payload['crop_status']=='outside_region' and not payload['detections']
        assert payload['receiver_id']==f'explicit-{receiver.server_port}'
    finally:
        for server in (bridge,receiver):server.shutdown();server.server_close()
        for thread in threads:thread.join(timeout=2)


def test_provisional_review_rejects_source_hash_drift(tmp_path):
    import hashlib
    study=module('offline_site_review','site_study.py')
    (tmp_path/'images').mkdir();(tmp_path/'capture.json').write_text('{}')
    image=tmp_path/'images/one.jpg';image.write_bytes(b'original')
    record={'capture_manifest_sha256':hashlib.sha256(b'{}').hexdigest(),'status':'provisional visual only',
            'samples':[{'image':'one.jpg','source_jpeg_sha256':hashlib.sha256(b'original').hexdigest(),'expected_class_set':[0,1]}]}
    path=tmp_path/'review.json';path.write_text(json.dumps(record))
    records=[{'image':'one.jpg','index':0,'scope':'off','crop':{'status':'located'},'predictions':[{'class_id':0},{'class_id':1}]}]
    assert study.review_comparison(records,path,tmp_path)['off']['exact_class_set_matches']==1
    image.write_bytes(b'changed')
    with pytest.raises(ValueError,match='JPEG differs'):study.review_comparison(records,path,tmp_path)


@pytest.mark.skipif(os.name!='posix',reason='board lease guard is POSIX')
@pytest.mark.parametrize('failure',['eof','lease','stalled','signal'])
def test_integrated_guard_stops_and_reaps_only_its_worker(tmp_path,failure):
    output=tmp_path/'run';output.mkdir();pidfile=tmp_path/'pid'
    worker=tmp_path/'worker.py'
    worker.write_text("import os,signal,time\nfrom pathlib import Path\n"
                      "assert os.environ['PORTABLE_GUARDED_WORKER']=='1'\n"
                      f"Path({str(pidfile)!r}).write_text(str(os.getpid()))\n"
                      "signal.signal(signal.SIGINT,lambda *_:exit(0))\nwhile True:time.sleep(.02)\n")
    if failure=='stalled':(output/'latest.json').write_text('{}')
    code=("from continuous_guard import supervise\n"
          f"raise SystemExit(supervise({[sys.executable,str(worker)]!r},{str(output)!r},"
          f"lease_seconds={.4 if failure=='lease' else 5},startup_seconds=5,stale_seconds=.4))")
    guard=subprocess.Popen([sys.executable,'-B','-c',code],cwd=CANDIDATE,stdin=subprocess.PIPE,
                           stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        deadline=time.monotonic()+5
        while not pidfile.exists() and time.monotonic()<deadline:time.sleep(.02)
        assert pidfile.exists()
        if failure=='eof':guard.stdin.close()
        if failure=='signal':guard.send_signal(signal.SIGINT)
        guard.wait(timeout=6)
        report=json.loads((tmp_path/'guard.json').read_text())
        expected={'eof':'host-disconnected','lease':'host-lease-expired','stalled':'worker-progress-timeout','signal':'stop-requested'}
        assert report['reason']==expected[failure] and report['worker_exit']==0
        with pytest.raises(ProcessLookupError):os.kill(int(pidfile.read_text()),0)
    finally:
        if guard.poll() is None:guard.kill();guard.wait()
        if not guard.stdin.closed:guard.stdin.close()
        guard.stderr.close()
