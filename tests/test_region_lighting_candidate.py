"""Independent candidate tests: no camera, SSH, sockets or SiMa runtime needed."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT/'candidates/region-lighting-v1'
sys.path.insert(0,str(CANDIDATE))
from candidate_preprocessing import (RegionPreprocessor, LightingCorrection,
    InspectionMetrics, contains, load_config, neutral_reference, validate_config)
sys.path.remove(str(CANDIDATE))


@pytest.fixture
def config():
    return load_config(CANDIDATE/'config.example.json')


def image_with_board():
    image = np.full((720,1280,3),190,np.uint8)
    cv2.rectangle(image,(540,300),(740,365),(180,50,20),-1)
    for x in range(550,730,20):
        cv2.rectangle(image,(x,320),(x+5,340),(215,215,215),-1)
    return image


class FakeTracker:
    def __init__(self):
        self.clears = 0
        self.updates = 0
        self.found = {'status':'located','seed_quad':[[160,140],[360,140],[360,205],[160,205]],
                      'crop_quad':[[144,124],[376,124],[376,221],[144,221]]}
    def clear(self):
        self.clears += 1
    def update(self,image,now):
        self.updates += 1
        self.shape = image.shape
        return copy.deepcopy(self.found), {'source':'tracked'}


def test_example_cannot_run_on_board(config):
    with pytest.raises(ValueError,match='draft config'):
        validate_config(config,require_approved=True)


@pytest.mark.parametrize('change',[
    lambda c:c.update(frame_size=[640,480]),
    lambda c:c['region'].update(entry_xyxy=[0,0,10,10]),
    lambda c:c['region'].update(exit_xyxy=[-1,0,1200,700]),
    lambda c:c['region'].update(entry_xyxy=[420.,200,860,520]),
    lambda c:c['region'].update(entry_frames=0),
    lambda c:c['region'].update(entry_frames=True),
    lambda c:c['region'].update(max_gap_seconds=float('nan')),
    lambda c:c['lighting'].update(scope='auto'),
    lambda c:c['lighting'].update(gains_bgr=[1,1,float('inf')]),
    lambda c:c['lighting'].update(gains_bgr=[3,1,1]),
])
def test_bad_configs_fail_closed(config,change):
    change(config)
    with pytest.raises((ValueError,TypeError)):
        validate_config(config)


def test_containment_does_not_clip():
    assert contains([[1,1],[9,1],[9,9],[1,9]],[0,0,10,10])
    assert not contains([[1,1],[10,1],[10,9],[1,9]],[0,0,10,10])
    assert not contains([[1,1],[float('nan'),1],[9,9],[1,9]],[0,0,10,10])


def test_empty_gate_never_localizes(config):
    tracker = FakeTracker()
    found,_ = RegionPreprocessor(config,tracker).update(np.full((720,1280,3),190,np.uint8),1.)
    assert found['status']=='outside_region' and tracker.updates==0


def test_entry_debounce_and_global_coordinate_restore(config):
    tracker = FakeTracker()
    processor = RegionPreprocessor(config,tracker)
    first,_ = processor.update(image_with_board(),1.)
    found,pose = processor.update(image_with_board(),1.03)
    assert first['status']=='entering_region' and found['status']=='located'
    assert tracker.shape==(400,520,3)
    assert np.array_equal(found['crop_quad'],np.float32(tracker.found['crop_quad'])+[380,160])
    assert pose['region_pass_id']==1


def test_exit_clears_tracking_immediately(config):
    tracker=FakeTracker(); processor=RegionPreprocessor(config,tracker)
    processor.update(image_with_board(),1.); processor.update(image_with_board(),1.03)
    tracker.found['crop_quad'][0]=[-1,124]
    found,pose=processor.update(image_with_board(),1.06)
    assert found['status']=='outside_region' and not processor.active
    assert pose['region_pass_id'] is None and tracker.clears


def test_hysteresis_allows_active_crop_outside_inner_zone(config):
    tracker=FakeTracker(); processor=RegionPreprocessor(config,tracker)
    processor.update(image_with_board(),1.); processor.update(image_with_board(),1.03)
    tracker.found['crop_quad'][0]=[20,124]  # x400: outside entry, inside exit.
    found,_=processor.update(image_with_board(),1.06)
    assert found['status']=='located'
    processor.reset()
    found,_=processor.update(image_with_board(),1.09)
    assert found['status']=='outside_region'


@pytest.mark.parametrize('timestamp',[2.,1.,.5])
def test_gap_or_nonmonotonic_time_restarts_debounce(config,timestamp):
    tracker=FakeTracker(); processor=RegionPreprocessor(config,tracker)
    processor.update(image_with_board(),1.); processor.update(image_with_board(),1.03)
    found,_=processor.update(image_with_board(),timestamp)
    assert found['status']=='entering_region' and not processor.active


def test_unknown_never_keeps_old_pose(config):
    tracker=FakeTracker(); processor=RegionPreprocessor(config,tracker)
    processor.update(image_with_board(),1.); processor.update(image_with_board(),1.03)
    tracker.found={'status':'unknown','reason':'ambiguous'}
    found,_=processor.update(image_with_board(),1.06)
    assert found=={'status':'unknown','reason':'ambiguous'} and not processor.active


def test_second_board_invalidates_cached_tracker(config):
    tracker=FakeTracker(); processor=RegionPreprocessor(config,tracker)
    processor.update(image_with_board(),1.); processor.update(image_with_board(),1.03)
    image=image_with_board(); cv2.rectangle(image,(540,440),(740,490),(180,50,20),-1)
    found,_=processor.update(image,1.06)
    assert found['status']=='unknown' and 'multiple' in found['reason']
    assert tracker.updates==2 and not processor.active


def test_three_boards_global_ambiguous_but_zone_locates(config):
    import fast_crop_inference
    image=image_with_board()
    for x in (40,1010):
        cv2.rectangle(image,(x,300),(x+200,365),(180,50,20),-1)
    assert fast_crop_inference.select_crop(image)['status']=='unknown'
    processor=RegionPreprocessor(config)
    processor.update(image,1.)
    found,_=processor.update(image,1.03)
    assert found['status']=='located'
    assert contains(found['crop_quad'],config['region']['entry_xyxy'])
    assert 500<np.mean(found['seed_quad'],axis=0)[0]<800


def test_wrong_frame_clears_state(config):
    processor=RegionPreprocessor(config,FakeTracker())
    processor.active=True
    with pytest.raises(ValueError):
        processor.update(np.zeros((20,20,3),np.uint8),1.)
    assert not processor.active


def test_identity_and_off_are_pixel_exact():
    pixels=np.random.default_rng(1).integers(0,256,(50,60,3),dtype=np.uint8)
    assert np.array_equal(LightingCorrection({'scope':'both','gains_bgr':[1,1,1]}).apply(pixels),pixels)
    assert np.array_equal(LightingCorrection({'scope':'off','gains_bgr':[2,1,1]}).apply(pixels),pixels)


def test_channel_lut_rounding_and_clipping():
    image=np.arange(256,dtype=np.uint8).reshape(16,16,1).repeat(3,axis=2)
    correction=LightingCorrection({'scope':'both','gains_bgr':[2.,.5,1.3]})
    expected=np.clip(np.rint(image.astype(float)*[2.,.5,1.3]),0,255).astype(np.uint8)
    assert np.array_equal(correction.apply(image),expected)
    assert np.array_equal(image[:,:,0],np.arange(256,dtype=np.uint8).reshape(16,16))


def test_localization_only_does_not_change_model_pixels():
    image=np.full((20,30,3),[80,160,160],np.uint8)
    light=LightingCorrection({'scope':'localization','gains_bgr':[1.6,.8,.8]})
    assert np.array_equal(light.model_crop(image),image)
    assert not np.array_equal(light.apply(image),image)


def test_model_lighting_keeps_letterbox_pad114():
    spec=importlib.util.spec_from_file_location('candidate_crop_geometry',CANDIDATE/'crop_geometry.py')
    geometry=importlib.util.module_from_spec(spec);spec.loader.exec_module(geometry)
    letterbox=geometry.letterbox
    light=LightingCorrection({'scope':'both','gains_bgr':[2,1,1]})
    model,_=letterbox(light.model_crop(np.full((50,200,3),[80,60,40],np.uint8)))
    assert np.all(model[0]==114) and model[640,640,0]==160


def test_neutral_reference_corrects_yellow_cast():
    image=np.full((40,40,3),[80,160,160],np.uint8)
    ref=neutral_reference(image,[0,0,40,40])
    corrected=LightingCorrection({'scope':'both',**ref}).apply(image)
    assert np.max(corrected[0,0])-np.min(corrected[0,0])<=1
    assert ref['gains_bgr'][0]>1


@pytest.mark.parametrize('colour',[(0,150,150),(250,250,250),(20,230,230)])
def test_bad_neutral_reference_refused(colour):
    with pytest.raises(ValueError):
        neutral_reference(np.full((20,20,3),colour,np.uint8),[0,0,20,20])


def test_textured_neutral_patch_refused():
    image=np.full((20,20,3),50,np.uint8);image[:10]=200
    with pytest.raises(ValueError,match='uniform'):
        neutral_reference(image,[0,0,20,20])


def test_metrics_do_not_count_unknown_as_model_calls():
    metrics=InspectionMetrics(0.)
    metrics.record('unknown',False,1.)
    metrics.record('outside_region',False,2.)
    result=metrics.record('located',True,3.)
    assert result['processing_iterations']==3 and result['model_calls']==1
    assert result['model_calls_per_second']==pytest.approx(1/3)


def test_launcher_refuses_before_ssh_without_explicit_switchover(tmp_path):
    # Use the offline host environment with existing paramiko; never install anything.
    python=ROOT/'local/host-env/bin/python'
    if not python.exists():
        pytest.skip('host environment not installed')
    result=subprocess.run([str(python),str(CANDIDATE/'run_coordinate_browser.py'),
                           '--output',str(tmp_path/'no-output'),'--preprocessing-config',
                           str(CANDIDATE/'config.example.json')],capture_output=True,text=True)
    assert result.returncode==2 and '--confirm-idle-board' in result.stderr
    assert not (tmp_path/'no-output').exists()
    # Even an explicit acknowledgement cannot activate the unreviewed example.
    result=subprocess.run([str(python),str(CANDIDATE/'run_coordinate_browser.py'),
                           '--output',str(tmp_path/'no-output'),'--preprocessing-config',
                           str(CANDIDATE/'config.example.json'),'--confirm-idle-board'],capture_output=True,text=True)
    assert result.returncode!=0 and 'draft config' in result.stderr
    assert not (tmp_path/'no-output').exists()


def test_supervisor_refuses_without_switchover_before_creating_session_root(tmp_path):
    output=tmp_path/'no-sessions'
    result=subprocess.run([sys.executable,str(CANDIDATE/'supervise.py'),'--config',str(tmp_path/'missing-private.json'),
                           '--preprocessing-config',str(CANDIDATE/'config.example.json'),'--session-root',str(output)],
                          capture_output=True,text=True)
    assert result.returncode==2 and '--confirm-idle-board' in result.stderr
    assert not output.exists()


def test_replay_cli_is_camera_free_and_writes_evidence(tmp_path):
    images=tmp_path/'images';images.mkdir()
    yellow_image=image_with_board()
    yellow_image[:,:,0]=np.rint(yellow_image[:,:,0].astype(float)*.5).astype(np.uint8)
    for i in range(3):
        cv2.imwrite(str(images/f'{i:03}.png'),yellow_image)
    config=load_config(CANDIDATE/'config.example.json')
    config['lighting']['gains_bgr']=[1.6,.8,.8]
    config_path=tmp_path/'replay-config.json';config_path.write_text(json.dumps(config))
    output=tmp_path/'evidence'
    result=subprocess.run([sys.executable,str(CANDIDATE/'replay.py'),'--input',str(images),
                           '--config',str(config_path),'--output',str(output),
                           '--lighting-ablation','--compare-full-frame','--save-every','1'],
                          capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    report=json.loads((output/'report.json').read_text())
    assert report['frames']==3 and set(report['variants'])=={'off','localization','both'}
    assert report['variants']['off']['status_counts']['located']==2
    assert len(list(output.glob('*-model-bgr.png')))==6
    rows=[json.loads(line) for line in (output/'frames.jsonl').read_text().splitlines()]
    assert len(rows)==9 and not any(row['model_called'] for row in rows)
    second={row['variant']:row for row in rows if row['frame_index']==1}
    assert second['off']['prepared_bgr_sha256']==second['localization']['prepared_bgr_sha256']
    assert second['both']['prepared_bgr_sha256']!=second['off']['prepared_bgr_sha256']
    assert len({row['source_pixels_sha256'] for row in rows})==1


def test_candidate_graph_allows_distinct_private_receiver_port():
    command = [sys.executable, '-c', "from latest_frame_graph import graph; print(graph('192.168.1.50',5110))"]
    result = subprocess.run(command,cwd=CANDIDATE,capture_output=True,text=True)
    assert result.returncode==0 and 'port=5110' in result.stdout


def test_worker_integration_skips_noneligible_frames(tmp_path,monkeypatch,config,continuous=False):
    monkeypatch.syspath_prepend(str(CANDIDATE))
    import types
    gi=types.ModuleType('gi');gi.require_version=lambda *args:None
    repo=types.ModuleType('gi.repository');gi.repository=repo
    handlers={}
    class Buffer:
        pts=123
        def get_size(self):return 1280*720*3//2
        def extract_dup(self,*args):return bytes(self.get_size())
    class Sample:
        def get_buffer(self):return Buffer()
    class Sink:
        count=0
        def emit(self,*args):
            self.count+=1
            if self.count<=4:return Sample()
            handlers['stop'](None,None)
            return None
    sink=Sink()
    class Pipeline:
        def get_by_name(self,name):
            if name=='input':return sink
            if name=='camera':return types.SimpleNamespace(set_property=lambda *args:None)
            return types.SimpleNamespace(get_property=lambda *args:types.SimpleNamespace(get_value=lambda *args:4))
        def set_state(self,*args):return True
        def get_bus(self):return types.SimpleNamespace(pop_filtered=lambda *args:None)
    repo.Gst=types.SimpleNamespace(init=lambda *args:None,parse_launch=lambda *args:Pipeline(),
        State=types.SimpleNamespace(PLAYING=1,NULL=0),StateChangeReturn=types.SimpleNamespace(FAILURE=-1),
        MessageType=types.SimpleNamespace(ERROR=1,EOS=2),SECOND=1,CLOCK_TIME_NONE=-1)
    mpk=types.ModuleType('mpk_parser');mpk.Parser=lambda *args:None
    sima=types.ModuleType('sima');operations=types.ModuleType('sima.operations')
    model_calls=[]
    class Runner:
        def __init__(self,*args):pass
        def configure(self,*args):pass
        def run(self,packed):model_calls.append(packed);return []
    operations.SimaModelRunner=Runner
    ev=types.ModuleType('ev_transforms');ev.transforms=object()
    for name,module in [('gi',gi),('gi.repository',repo),('mpk_parser',mpk),('sima',sima),
                        ('sima.operations',operations),('ev_transforms',ev)]:
        monkeypatch.setitem(sys.modules,name,module)
    spec=importlib.util.spec_from_file_location('isolated_candidate_worker',CANDIDATE/'latest_frame_stream.py')
    worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    monkeypatch.setattr(worker.signal,'signal',lambda signum,handler:handlers.update(stop=handler))
    class Software:
        def __init__(self,*args):pass
        def check_output_layouts(self):pass
        def encode(self,tensor):return tensor
        def decode(self,heads):return heads
    monkeypatch.setattr(worker,'SoftwareTransforms',Software)
    prediction=np.float32([640,640,100,50,.9,0,0,0]).reshape(1,8,1)
    monkeypatch.setattr(worker,'decode_candidates',lambda *args:prediction)
    monkeypatch.setattr(worker,'graph',lambda *args:'mock graph')
    class Processor:
        def __init__(self,config):
            self.tracker=types.SimpleNamespace(full=0,tracked=0,failures=0)
            self.light=LightingCorrection(config['lighting'])
            self.index=0
        def update(self,image,now):
            status=['entering_region','located','unknown','outside_region'][self.index];self.index+=1
            return {'status':status,'reason':None,'crop_quad':[[500,280],[760,280],[760,400],[500,400]]},{'source':'full'}
    monkeypatch.setattr(worker,'RegionPreprocessor',Processor)
    # Publisher is stubbed: the real worker still receives unmodified source NV12.
    publisher=types.ModuleType('coordinate_publisher')
    published=[]
    class Publisher:
        sent=4;replaced=0;errors=[]
        def __init__(self,*args):pass
        def submit(self,result,raw):published.append((copy.deepcopy(result),raw))
        def close(self):pass
    publisher.CoordinatePublisher=Publisher
    monkeypatch.setitem(sys.modules,'coordinate_publisher',publisher)
    release=tmp_path/'release';assets=release/'assets'
    (assets/'provenance').mkdir(parents=True);(assets/'provenance/mpk.json').write_text('{}')
    (assets/'share/processmla').mkdir(parents=True);(assets/'share/processmla/yolov8_stage1_mla.elf').write_bytes(b'fake')
    (release/'release.json').write_text(json.dumps({'assets':{}}))
    approved=tmp_path/'config.json';config['approved_for_trial']=True;approved.write_text(json.dumps(config))
    if continuous:monkeypatch.setenv('PORTABLE_GUARDED_WORKER','1')
    args=types.SimpleNamespace(continuous=continuous,seconds=0 if continuous else 15,track_pose=True,coordinates_only=True,host='192.168.1.50',port=5110,
        feature_roi=True,release=release,output=tmp_path/'run',fast_transforms=False,cpp_library=None,
        preprocessing_config=approved,rtsp='rtsp://not-contacted',optimized=True)
    worker.run(args)
    report=json.loads((args.output/'worker.json').read_text())
    assert len(model_calls)==1 and len(published)==4
    assert report['model_calls']==1 and report['processing_iterations']==4 and report['unknown']==1
    assert report['status_counts']=={'entering_region':1,'located':1,'unknown':1,'outside_region':1}
    assert len(published[1][0]['detections'])==1
    assert contains(published[1][0]['detections'][0]['source_quad'],[500,280,761,401])
    assert all(not published[index][0]['detections'] for index in (0,2,3))
    assert all(raw==bytes(1280*720*3//2) for result,raw in published)
    assert published[-1][0]['metrics']['model_calls']==1


def test_calibrate_cli_does_not_overwrite_or_approve(tmp_path):
    image=tmp_path/'reference.png';cv2.imwrite(str(image),np.full((40,40,3),[80,160,160],np.uint8))
    output=tmp_path/'calibrated.json'
    command=[sys.executable,str(CANDIDATE/'calibrate.py'),'--image',str(image),'--neutral-xyxy','0','0','40','40',
             '--config',str(CANDIDATE/'config.example.json'),'--output',str(output)]
    assert subprocess.run(command,capture_output=True).returncode==0
    config=json.loads(output.read_text());assert not config['approved_for_trial']
    original=output.read_bytes()
    assert subprocess.run(command,capture_output=True).returncode!=0
    assert output.read_bytes()==original
