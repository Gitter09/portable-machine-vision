"""Reproducible OFFLINE site study: saved JPEGs only, no camera/SSH/network.

Static eligibility deliberately uses entry_frames=1 with a fresh tracker per image:
1Hz captures cannot establish two consecutive video frames or optical-flow parity.
FP32 predictions are sensitivity diagnostics, NEVER unlabelled accuracy scores.
"""
from __future__ import annotations
import argparse
import ast
import collections
import copy
import hashlib
import json
from pathlib import Path
import time

import cv2
import numpy as np

from candidate_preprocessing import RegionPreprocessor, neutral_reference, contains
from crop_geometry import letterbox, detection_rows, source_quad
from portable_tensor_parity import LABELS, digest
from fast_crop_inference import select_crop
import portable_hybrid_crop as hybrid

REGIONS = {
    'upper_wide': ([360,25,1000,300],[320,0,1040,335]),
    'upper_medium': ([400,25,980,295],[360,0,1020,330]),
    'upper_high': ([400,25,980,265],[360,0,1020,300]),
    'left': ([280,140,610,560],[240,100,650,600]),
    'right': ([710,130,1010,560],[670,90,1050,600]),
    'lower': ([350,395,1010,650],[310,355,1050,690]),
    'upper_left': ([330,30,740,300],[290,0,780,340]),
    'upper_right': ([570,30,1010,325],[530,0,1050,365]),
}
PATCHES = ([600,270,640,310],[570,260,610,300])


def read_capture(root):
    manifest = json.loads((root/'capture.json').read_text())
    expected = {row['image']:row['jpeg_sha256'] for row in manifest['images']}
    rows = []
    for meta in sorted((root/'metadata').glob('*.json')):
        record = json.loads(meta.read_text())
        path = (root/record['image']).resolve()
        if not path.is_relative_to(root.resolve()) or digest(path) != expected[record['image']]:
            raise ValueError('capture image path/hash mismatch')
        image = cv2.imread(str(path))
        if image is None or image.shape != (720,1280,3):
            raise ValueError('invalid saved camera image')
        rows.append({'name':path.name,'image':image,'record':record})
    if len(rows) != manifest['saved_images'] or len(rows) != len(expected) or len({r['name'] for r in rows}) != len(rows):
        raise ValueError('capture inventory is incomplete')
    return rows


def proposed_reference(rows):
    references = []
    for row in rows:
        for patch in PATCHES:
            reference = neutral_reference(row['image'],patch)
            references.append({'image':row['name'],**reference})
    gains = np.median([r['gains_bgr'] for r in references],axis=0).tolist()
    return {'gains_bgr':gains,'references':references,
            'assumption':'Glossy turntable diffuse patches presumed neutral, NOT owner-confirmed calibration.',
            'decision_rule':'Do not activate correction merely because it neutralises the assumed reference.'}


def make_config(template, region, scope, gains, static=False):
    config = copy.deepcopy(template)
    inner,outer = REGIONS[region]
    config['region'].update(entry_xyxy=inner,exit_xyxy=outer,entry_frames=1 if static else 2)
    config['lighting'].update(scope=scope,gains_bgr=gains)
    config['approved_for_trial'] = False
    return config


def eligible(config, image):
    # Independent snapshots: no invented30Hz continuity between1Hz site captures.
    processor = RegionPreprocessor(config)
    found,pose = processor.update(image,1.)
    return found,pose,processor


def geometry_sweep(rows, template, gains):
    summaries = {}
    for name in REGIONS:
        config = make_config(template,name,'off',gains,static=True)
        results = [eligible(config,row['image'])[0] for row in rows]
        summaries[name] = {'entry_xyxy':config['region']['entry_xyxy'],
                           'exit_xyxy':config['region']['exit_xyxy'],
                           'static_status_counts':dict(collections.Counter(r['status'] for r in results)),
                           'reasons':dict(collections.Counter(r.get('reason') or 'located' for r in results))}
    return summaries


def predict(session, prepared, inverse):
    tensor = np.ascontiguousarray(prepared[:,:,::-1].transpose(2,0,1)[None],dtype=np.float32)/np.float32(255)
    output = session.run(None,{session.get_inputs()[0].name:tensor})
    if len(output) != 1 or output[0].shape != (1,8,33600):
        raise ValueError('reference model output contract differs')
    predictions = detection_rows(output[0],threshold=.05,iou=.45)[:100]
    for detection in predictions:
        detection['label'] = LABELS[detection['class_id']]
        detection['source_quad'] = source_quad(detection['model_xywh'],inverse).tolist()
    return predictions


def annotate(image, config, found, predictions, title):
    canvas = image.copy()
    for key,colour in [('entry_xyxy',(255,120,30)),('exit_xyxy',(30,180,230))]:
        bounds = config['region'][key]
        cv2.rectangle(canvas,tuple(bounds[:2]),tuple(bounds[2:]),colour,2)
    if found['status'] == 'located':
        cv2.polylines(canvas,[np.int32(found['crop_quad'])],True,(30,180,30),2)
    for detection in predictions:
        quad = np.int32(detection['source_quad'])
        cv2.polylines(canvas,[quad],True,(0,0,220),2)
        cv2.putText(canvas,f"{detection['label']} {detection['score']:.2f}",tuple(quad[0]),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,0,220),1)
    cv2.putText(canvas,title,(20,700),cv2.FONT_HERSHEY_SIMPLEX,.6,(0,0,0),2)
    return canvas


def model_ablation(rows, template, gains, session, output):
    records = []
    for index,row in enumerate(rows):
        for scope in ('off','localization','both'):
            config = make_config(template,'upper_wide',scope,gains,static=True)
            found,pose,processor = eligible(config,row['image'])
            predictions = []
            prepared_sha = None
            if found['status'] == 'located':
                crop,_,matrix = hybrid.base.crop_pixels(row['image'],found['crop_quad'])
                prepared,transform = letterbox(processor.light.model_crop(crop))
                prepared_sha = hashlib.sha256(prepared.tobytes()).hexdigest()
                predictions = predict(session,prepared,np.linalg.inv(transform@matrix))
                if not contains(found['crop_quad'],config['region']['entry_xyxy']):
                    raise AssertionError('eligible crop escaped entry zone')
            record = {'index':index,'image':row['name'],'source_capture_unix':row['record']['capture_unix'],
                      'scope':scope,'crop':found,'pose':pose,'predictions':predictions,
                      'prepared_bgr_sha256':prepared_sha,'reference_fp32_only':True,'human_labels':None}
            records.append(record)
            if index % 5 == 0 or (scope == 'off' and found['status'] == 'located'):
                canvas = annotate(row['image'],config,found,predictions,f"{scope}; static {found['status']}; FP32 DIAGNOSTIC, no labels")
                cv2.imwrite(str(output/'overlays'/f'{index:03}-{scope}.jpg'),canvas)
        print(f'site snapshot{index+1}/{len(rows)}',flush=True)
    return records


def summarise_predictions(records):
    summaries = {}
    for scope in ('off','localization','both'):
        rr = [r for r in records if r['scope'] == scope]
        counts = collections.Counter(r['crop']['status'] for r in rr)
        class_frames = collections.Counter()
        conflict_frames = 0
        for row in rr:
            classes = set(p['class_id'] for p in row['predictions'])
            class_frames.update(LABELS[c] for c in classes)
            conflict_frames += int({0,2}.issubset(classes) or {1,3}.issubset(classes))
        summaries[scope] = {'static_status_counts':dict(counts),'candidate_class_frames':dict(class_frames),
                            'conflicting_candidate_frames':conflict_frames,
                            'no_labelled_accuracy_available':True}
    return summaries


def review_comparison(records, review_path, capture):
    review = json.loads(review_path.read_text())
    if review['capture_manifest_sha256'] != digest(capture/'capture.json'):
        raise ValueError('visual review capture identity differs')
    labels = {}
    for sample in review['samples']:
        path = (capture/'images'/sample['image']).resolve()
        if not path.is_relative_to((capture/'images').resolve()) or digest(path) != sample['source_jpeg_sha256']:
            raise ValueError('visual review source JPEG differs')
        expected = sample['expected_class_set']
        if (not all(type(v) is int for v in expected) or
                set(expected) not in ({0,1},{0,3},{1,2},{2,3}) or len(expected)!=2):
            raise ValueError('visual review must declare one IC state and one terminal state')
        if sample['image'] in labels:
            raise ValueError('duplicate visual review image')
        labels[sample['image']] = set(expected)
    summary = {'scope':review['status'],'review_sha256':digest(review_path)}
    for scope in ('off','localization','both'):
        eligible_rows = [r for r in records if r['scope']==scope and r['crop']['status']=='located']
        disagreements = []
        unreviewed = []
        for row in eligible_rows:
            if row['image'] not in labels:
                unreviewed.append(row['index'])
            elif {p['class_id'] for p in row['predictions']} != labels[row['image']]:
                disagreements.append(row['index'])
        summary[scope] = {'eligible':len(eligible_rows),'unreviewed_indices':unreviewed,
                          'class_set_disagreement_indices':disagreements,
                          'exact_class_set_matches':len(eligible_rows)-len(unreviewed)-len(disagreements)}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--review',type=Path,help='optional source-hash-bound provisional visual class-set review')
    args = parser.parse_args()
    if not args.model.is_file():
        parser.error('existing local reference ONNX required; no automatic download')
    template = json.loads(Path(__file__).with_name('config.example.json').read_text())
    rows = read_capture(args.capture)
    args.output.mkdir(parents=True,exist_ok=False)
    (args.output/'overlays').mkdir()
    reference = proposed_reference(rows)
    regions = geometry_sweep(rows,template,reference['gains_bgr'])
    import onnxruntime as ort
    options = ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1
    session = ort.InferenceSession(str(args.model),sess_options=options,providers=['CPUExecutionProvider'])
    if session.get_inputs()[0].shape != [1,3,1280,1280]:
        raise ValueError('reference model input differs')
    if ast.literal_eval(session.get_modelmeta().custom_metadata_map['names']) != dict(enumerate(LABELS)):
        raise ValueError('reference class order differs')
    records = model_ablation(rows,template,reference['gains_bgr'],session,args.output)
    (args.output/'predictions.json').write_text(json.dumps(records,indent=2))
    report = {'scope':'Development sensitivity study on43 correlated lossy1Hz JPEGs; NOT labelled accuracy, optical flow or board FPS',
              'capture_manifest_sha256':digest(args.capture/'capture.json'),'reference_model_sha256':digest(args.model),
              'source_images':len(rows),'provisional_reference':reference,'region_sweep':regions,
              'ablation':summarise_predictions(records),
              'full_frame_static_statuses':dict(collections.Counter(select_crop(r['image'])['status'] for r in rows)),
              'selected_region':'upper_wide','selected_lighting_scope':'off',
              'selection_reason':'Upper diffuse arc has best static eligibility among tested regions; unchanged model pixels and no assumed-neutral correction until physical validation.',
              'live_entry_frames':2,'static_entry_frames':1,
              'limitations':['No human physical-state labels; no false accept/reject/accuracy scores.',
                             '1Hz snapshots cannot validate LK flow, dwell time or consecutive live frames.',
                             'Reference FP32 is not compiled/native parity; correction must not be chosen by confidence alone.',
                             'Strong glare and shadows remain; gains cannot recover clipped/occluded component detail.']}
    if args.review:
        report['provisional_visual_comparison'] = review_comparison(records,args.review,args.capture)
    (args.output/'report.json').write_text(json.dumps(report,indent=2))
    config = make_config(template,'upper_wide','off',[1.,1.,1.])
    config['offline_review'] = {'capture_manifest_sha256':report['capture_manifest_sha256'],
                                'reference_model_sha256':report['reference_model_sha256'],
                                'status':'offline geometry reviewed; live trial and physical labels still required'}
    (args.output/'site-config.json').write_text(json.dumps(config,indent=2))
    print(json.dumps({'region_sweep':regions,'ablation':report['ablation'],'provisional_gains_bgr':reference['gains_bgr']},indent=2))


if __name__ == '__main__':
    main()
