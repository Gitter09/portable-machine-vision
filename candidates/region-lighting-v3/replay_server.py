"""LOCAL files only: exercise streaming/zone UI without camera, SSH or board access.
Optional CPU FP32 reference inference is NOT compiled-board performance evidence.
"""
import argparse
import collections
import hashlib
import http.server
import json
from pathlib import Path
import threading
import time

import cv2
import numpy as np

from candidate_preprocessing import RegionPreprocessor, load_config
from crop_geometry import letterbox
from inspection_stream import InspectionStream
from replay import frames
import portable_hybrid_crop as hybrid

HERE = Path(__file__).resolve().parent


class ReplayReceiver:
    def __init__(self):
        self.lock = threading.Lock()
        self.changed = threading.Condition(self.lock)
        self.stop = threading.Event()
        self.revision = 0
        self.frames = collections.OrderedDict()
        self.result = None
        self.latest = None
        self.started = time.monotonic()
        self.calls = 0
        self.errors = []

    def publish(self, image, result):
        ok, jpeg = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            raise ValueError('replay JPEG failed')
        jpeg = jpeg.tobytes()
        key = hashlib.sha256(jpeg).hexdigest()
        with self.changed:
            self.frames[key] = jpeg
            self.frames.move_to_end(key)
            while len(self.frames) > 90:
                self.frames.popitem(last=False)
            self.latest = key
            self.result = dict(result, frame_sha256=key, received_unix=time.time())
            self.revision += 1
            self.changed.notify_all()

    def current(self):
        with self.lock:
            if self.result is None:
                return {'state': 'waiting', 'detections': []}
            result = dict(self.result)
            result['state'] = 'matched' if time.time() - result['received_unix'] <= .5 else 'stale'
            result['image_url'] = '/frames/' + result['frame_sha256'] + '.jpg'
            return result

    def image(self, key=None):
        with self.lock:
            return self.frames.get(key or self.latest)

    def summary(self):
        with self.lock:
            elapsed = time.monotonic() - self.started
            return {'decoded_frames': self.revision, 'metadata_results': self.revision,
                    'decoded_arrival_fps': self.revision / max(elapsed, .001),
                    'board_metrics': (self.result or {}).get('metrics'), 'host_errors': list(self.errors),
                    'mode': 'OFFLINE LOCAL REPLAY; CPU reference, NOT board/camera FPS'}


def replay_worker(receiver, args):
    try:
        config = load_config(args.config)
        processor = RegionPreprocessor(config)
        session = None
        if args.model:
            import onnxruntime as ort
            from site_study import predict
            options = ort.SessionOptions()
            options.intra_op_num_threads = 1
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(str(args.model), options, providers=['CPUExecutionProvider'])
        source_started = time.monotonic()
        for sequence, timestamp, image, name in frames(args.input, args.fps):
            if receiver.stop.is_set():
                break
            # Never manufacture motion between stills; retain source cadence.
            due = source_started + timestamp - 1
            if receiver.stop.wait(max(0, due - time.monotonic())):
                break
            began = time.monotonic()
            found, pose = processor.update(image, timestamp)
            detections = []
            if found['status'] == 'located' and session is not None:
                crop, _, matrix = hybrid.base.crop_pixels(image, found['crop_quad'])
                prepared, transform = letterbox(processor.light.model_crop(crop))
                detections = predict(session, prepared, np.linalg.inv(transform @ matrix))
                receiver.calls += 1
            elapsed = max(.001, time.monotonic() - receiver.started)
            receiver.publish(image, {'sequence': sequence, 'crop_status': found['status'],
                'crop_reason': found.get('reason'), 'pose': pose, 'detections': detections,
                'processing_ms': 1000 * (time.monotonic() - began),
                'metrics': {'model_calls_per_second': receiver.calls / elapsed},
                'mode': 'OFFLINE REPLAY; CPU FP32' if session else 'OFFLINE REPLAY; zone gating ONLY; no model calls',
                'source_file': name})
    except Exception as error:
        receiver.errors.append(repr(error))
        print('Replay failed:', repr(error), flush=True)
    # Leave the server available; freshness expiry must clear the last result.


def handler_for(receiver):
    inspection = InspectionStream(receiver)
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = self.path.split('?')[0]
            try:
                if path == '/inspection.mjpg':
                    inspection.serve(self)
                    return
                if path == '/live.mjpg':
                    self.send_response(200)
                    self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
                    self.end_headers()
                    last = None
                    while not receiver.stop.is_set():
                        with receiver.changed:
                            revision = receiver.revision
                        jpeg = receiver.image()
                        if jpeg and revision != last:
                            self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ' +
                                             str(len(jpeg)).encode() + b'\r\n\r\n' + jpeg + b'\r\n')
                            self.wfile.flush()
                            last = revision
                        with receiver.changed:
                            receiver.changed.wait_for(lambda: receiver.revision != revision or receiver.stop.is_set(), .1)
                    return
                if path == '/':
                    page = (HERE/'coordinate_browser.html').read_text()
                    page = page.replace('<h1>Region and lighting candidate</h1>',
                                        '<h1>OFFLINE local replay — not live camera or board inference</h1>')
                    data, typ = page.encode(), 'text/html'
                elif path == '/candidate_view.js':
                    data, typ = (HERE/'candidate_view.js').read_bytes(), 'text/javascript'
                elif path == '/inspection.json':
                    data, typ = json.dumps(receiver.current()).encode(), 'application/json'
                elif path == '/stats.json':
                    data, typ = json.dumps(receiver.summary()).encode(), 'application/json'
                elif path.startswith('/frames/') and path.endswith('.jpg'):
                    data, typ = receiver.image(path[8:-4]), 'image/jpeg'
                    if data is None:
                        self.send_error(404)
                        return
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header('Content-Type', typ)
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--config', type=Path, default=HERE/'site-config.json')
    parser.add_argument('--model', type=Path, help='optional LOCAL fused FP32 ONNX; otherwise zone-only')
    parser.add_argument('--fps', type=float, default=1, help='image cadence only; videos use file FPS')
    parser.add_argument('--port', type=int, default=8092)
    args = parser.parse_args()
    if not args.input.exists() or (args.model and not args.model.is_file()) or not 0 < args.fps <= 60:
        parser.error('existing LOCAL input/model and fps in (0,60] required; no network sources')
    receiver = ReplayReceiver()
    server = http.server.ThreadingHTTPServer(('127.0.0.1', args.port), handler_for(receiver))
    threading.Thread(target=replay_worker, args=(receiver, args), daemon=True).start()
    print(f'OFFLINE REPLAY ONLY: http://127.0.0.1:{server.server_port}/ | no board/camera connection', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        receiver.stop.set()
        with receiver.changed:
            receiver.changed.notify_all()
        server.server_close()


if __name__ == '__main__':
    main()
