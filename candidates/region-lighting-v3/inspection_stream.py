"""Host-only, latest-result MJPEG. Never registers old boxes to newer video."""
import threading
import time

import cv2
import numpy as np

LABELS = ('IC missing', 'Terminal present', 'IC present', 'Terminal missing')
FRESH_SECONDS = .5


def render_inspection(result, jpeg, now=None):
    """Draw only on the JPEG looked up by this result's exact source hash."""
    now = time.time() if now is None else now
    fresh = (result.get('state') == 'matched' and
             0 <= now - result.get('received_unix', 0) <= FRESH_SECONDS)
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR) if fresh and jpeg else None
    if image is None:
        image = np.full((720, 1280, 3), 235, np.uint8)
        cv2.putText(image, 'Waiting for a fresh exact-frame inspection', (65, 360),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (53, 43, 32), 2)
    else:
        pose = result.get('pose') or {}
        for name, colour in [('entry_xyxy', (101, 43, 48)), ('exit_xyxy', (40, 140, 180))]:
            bounds = pose.get(name)
            if bounds is not None and np.asarray(bounds).shape == (4,) and np.isfinite(bounds).all():
                x1, y1, x2, y2 = np.asarray(bounds, dtype=int)
                cv2.rectangle(image, (x1, y1), (x2, y2), colour, 2)
        # Outside/entering/UNKNOWN must never retain component boxes.
        if result.get('crop_status') == 'located':
            for detection in result.get('detections', []):
                quad = np.asarray(detection.get('source_quad', []))
                class_id = detection.get('class_id')
                if quad.shape != (4, 2) or not np.isfinite(quad).all() or class_id not in range(4):
                    continue
                points = np.clip(quad, -10000, 10000).astype(np.int32)
                colour = (56, 47, 165) if class_id in (0, 3) else (71, 100, 23)
                cv2.polylines(image, [points], True, colour, 3)
                x, y = points[0]
                cv2.putText(image, LABELS[class_id], (max(0, x), max(22, y - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, .6, colour, 2)
        status = str(result.get('crop_status', 'unknown'))
        cv2.putText(image, f'Inspection zone: {status} | frame {result.get("sequence", "-")}',
                    (20, image.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX, .65, (53, 43, 32), 2)
    ok, encoded = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise ValueError('inspection JPEG encoding failed')
    return encoded.tobytes()


class InspectionStream:
    """One bounded rendered cache shared by consumers, no queue of old frames."""
    def __init__(self, receiver):
        self.receiver = receiver
        self.lock = threading.Lock()
        self.cached_key = None
        self.cached_jpeg = None

    def snapshot(self):
        result = self.receiver.current()
        jpeg = self.receiver.image(result.get('frame_sha256')) if result.get('state') == 'matched' else None
        key = (result.get('sequence'), result.get('frame_sha256'), result.get('received_unix'))
        if not jpeg or result.get('state') != 'matched':
            key = ('waiting',)
        with self.lock:
            if key != self.cached_key:
                self.cached_jpeg = render_inspection(result, jpeg)
                self.cached_key = key
            return key, self.cached_jpeg

    def serve(self, handler):
        handler.send_response(200)
        handler.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
        handler.send_header('Cache-Control', 'no-store')
        handler.end_headers()
        last = None
        sent_at = 0
        while not self.receiver.stop.is_set():
            # Capture revision BEFORE the snapshot so notifications cannot be lost.
            with self.receiver.changed:
                revision = self.receiver.revision
            key, jpeg = self.snapshot()
            if key != last or time.monotonic() - sent_at >= 1:
                handler.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ' +
                                    str(len(jpeg)).encode() + b'\r\n\r\n' + jpeg + b'\r\n')
                handler.wfile.flush()
                last, sent_at = key, time.monotonic()
            # Event-driven, not a fixed inter-read sleep. Timeout handles expiry.
            with self.receiver.changed:
                self.receiver.changed.wait_for(
                    lambda: self.receiver.revision != revision or self.receiver.stop.is_set(), timeout=.1)
