"""Camera-free replay of saved video/images; writes new evidence, never contacts a board."""
from __future__ import annotations
import argparse
import collections
import copy
import hashlib
import json
from pathlib import Path
import time

import cv2
import numpy as np

from candidate_preprocessing import RegionPreprocessor, load_config
from crop_geometry import letterbox
import portable_hybrid_crop as hybrid
from fast_crop_inference import select_crop
from portable_tensor_parity import digest


def frames(path, fps):
    if path.is_dir():
        images = sorted(p for p in path.iterdir() if p.suffix.lower() in ('.png','.jpg','.jpeg','.bmp'))
        if not images:
            raise ValueError('image directory contains no supported images')
        for index, image_path in enumerate(images):
            image = cv2.imread(str(image_path))
            if image is None:
                raise ValueError('cannot decode '+str(image_path))
            yield index, 1.+index/fps, image, image_path.name
        return
    if not path.is_file():
        raise ValueError('input must be an existing LOCAL video file or image directory; no camera/URL')
    if path.suffix.lower() in ('.png','.jpg','.jpeg','.bmp'):
        image = cv2.imread(str(path))
        if image is None:
            raise ValueError('cannot decode image')
        yield 0, 1., image, path.name
        return
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError('cannot open saved video')
        source_fps = capture.get(cv2.CAP_PROP_FPS)
        source_fps = source_fps if np.isfinite(source_fps) and source_fps > 0 else fps
        index = 0
        while True:
            ok, image = capture.read()
            if not ok:
                break
            yield index, 1.+index/source_fps, image, path.name
            index += 1
    finally:
        capture.release()


def replay(args):
    config = load_config(args.config)
    if not args.input.exists():
        raise ValueError('saved input does not exist; no live capture is attempted')
    configs = {'configured': config}
    if args.lighting_ablation:
        configs = {}
        for scope in ('off', 'localization', 'both'):
            variant = copy.deepcopy(config)
            variant['lighting']['scope'] = scope
            configs[scope] = variant
    processors = {name: RegionPreprocessor(value) for name,value in configs.items()}
    args.output.mkdir(parents=True, exist_ok=False)
    counts = {name: collections.Counter() for name in processors}
    reasons = {name: collections.Counter() for name in processors}
    durations = {name: [] for name in processors}
    full_counts = collections.Counter()
    total = 0
    with (args.output/'frames.jsonl').open('w') as log:
        for index, timestamp, image, source in frames(args.input, args.fps):
            if index >= args.max_frames:
                break
            pixel_sha = hashlib.sha256(image.tobytes()).hexdigest()
            for name,processor in processors.items():
                began = time.perf_counter()
                found, pose = processor.update(image, timestamp)
                ms = 1000*(time.perf_counter()-began)
                counts[name][found['status']] += 1
                reasons[name][found.get('reason') or 'located'] += 1
                durations[name].append(ms)
                row = {'frame_index':index,'source':source,'source_time_seconds':timestamp,
                       'source_pixels_sha256':pixel_sha,'variant':name,'crop':found,'pose':pose,
                       'localization_ms':ms,'model_called':False}
                if args.save_every and index % args.save_every == 0:
                    canvas = image.copy()
                    for bounds,colour in [(config['region']['entry_xyxy'],(255,100,40)),
                                          (config['region']['exit_xyxy'],(40,180,240))]:
                        cv2.rectangle(canvas,tuple(bounds[:2]),tuple(bounds[2:]),colour,2)
                    if found['status'] == 'located':
                        crop,_,_ = hybrid.base.crop_pixels(image,found['crop_quad'])
                        prepared,_ = letterbox(processor.light.model_crop(crop))
                        destination = args.output/f'{name}-{index:06}-model-bgr.png'
                        if not cv2.imwrite(str(destination),prepared):
                            raise OSError('failed to save model input')
                        row['prepared_bgr_sha256'] = hashlib.sha256(prepared.tobytes()).hexdigest()
                        cv2.polylines(canvas,[np.int32(found['crop_quad'])],True,(0,180,0),2)
                    cv2.putText(canvas,f"{name}: {found['status']}",(20,40),cv2.FONT_HERSHEY_SIMPLEX,.8,(0,0,0),2)
                    if not cv2.imwrite(str(args.output/f'{name}-{index:06}-overlay.jpg'),canvas):
                        raise OSError('failed to save replay overlay')
                log.write(json.dumps(row)+'\n')
            if args.compare_full_frame:
                original = select_crop(image)
                full_counts[original.get('reason') or original['status']] += 1
            total += 1
    if not total:
        raise ValueError('saved input yielded no frames')
    report = {'scope':'OFFLINE localization/crop replay only; NO model calls, board FPS, labelled accuracy or optical-latency qualification',
              'source':str(args.input.resolve()),'source_file_sha256':digest(args.input) if args.input.is_file() else None,
              'frames':total,'configs':configs,'original_full_frame_reasons':dict(full_counts),
              'variants':{name:{'status_counts':dict(counts[name]),'reasons':dict(reasons[name]),
                               'host_localization_mean_ms':float(np.mean(durations[name])),
                               'host_localization_p95_ms':float(np.percentile(durations[name],95))}
                          for name in processors}}
    (args.output/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--fps',type=float,default=30.,help='timestamps for image sequences/video with missing FPS')
    parser.add_argument('--max-frames',type=int,default=3000)
    parser.add_argument('--save-every',type=int,default=30,help='0 disables model-input/overlay images')
    parser.add_argument('--lighting-ablation',action='store_true')
    parser.add_argument('--compare-full-frame',action='store_true')
    args = parser.parse_args()
    if not np.isfinite(args.fps) or args.fps<=0 or not 1<=args.max_frames<=100000 or args.save_every<0:
        parser.error('positive finite FPS,1..100000 max frames and nonnegative save interval required')
    replay(args)


if __name__ == '__main__':
    main()
