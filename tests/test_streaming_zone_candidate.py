"""Host-only tests: no camera, board, credentials or production HTTP endpoints."""
import http.client
import http.server
import importlib.util
from pathlib import Path
import sys
import threading
import time

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT/'candidates/region-lighting-v3'


def load(name, filename):
    sys.path.insert(0, str(CANDIDATE))
    try:
        spec = importlib.util.spec_from_file_location(name, CANDIDATE/filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(CANDIDATE))


streaming = load('streaming_zone_renderer', 'inspection_stream.py')
replay = load('streaming_zone_replay', 'replay_server.py')
proxy = load('streaming_zone_proxy', 'frontend/serve.py')


def result(sequence=1, status='located'):
    return {'sequence': sequence, 'crop_status': status, 'pose': {'entry_xyxy': [50, 40, 250, 130],
            'exit_xyxy': [30, 20, 280, 160]}, 'detections': [{'class_id': 0, 'score': .8,
            'source_quad': [[90, 70], [140, 70], [140, 110], [90, 110]]}]}


def source():
    return np.full((180, 320, 3), 180, np.uint8)


def decoded(jpeg):
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)


def test_exact_frame_source_untouched_and_cache_bounded():
    receiver = replay.ReplayReceiver()
    receiver.publish(source(), result())
    original = receiver.image()
    stream = streaming.InspectionStream(receiver)
    key, annotated = stream.snapshot()
    assert annotated != original
    assert receiver.image() == original
    assert stream.snapshot() == (key, annotated)
    receiver.publish(source(), result(2))  # Same image hash, new result identity.
    assert stream.snapshot()[0] != key
    for n in range(110):
        receiver.publish(np.full((20, 20, 3), n, np.uint8), result(n))
    assert len(receiver.frames) == 90


@pytest.mark.parametrize('status', ['unknown', 'outside_region', 'entering_region'])
def test_nonlocated_never_draws_component_boxes(status):
    receiver = replay.ReplayReceiver()
    receiver.publish(source(), result(status=status))
    value = receiver.current()
    jpeg = receiver.image()
    drawn = decoded(streaming.render_inspection(value, jpeg))
    value['detections'] = []
    assert np.array_equal(drawn, decoded(streaming.render_inspection(value, jpeg)))


def test_stale_result_replaces_image_and_clears_boxes():
    receiver = replay.ReplayReceiver()
    receiver.publish(source(), result())
    stream = streaming.InspectionStream(receiver)
    assert stream.snapshot()[0] != ('waiting',)
    with receiver.lock:
        receiver.result['received_unix'] -= 2
    key, jpeg = stream.snapshot()
    assert key == ('waiting',)
    assert decoded(jpeg).shape == (720, 1280, 3)


def test_missing_exact_hash_never_draws_on_latest_frame():
    receiver = replay.ReplayReceiver()
    receiver.publish(source(), result())
    with receiver.lock:
        receiver.result['frame_sha256'] = 'a'*64
    assert streaming.InspectionStream(receiver).snapshot()[0] == ('waiting',)


def next_part(response):
    while True:
        line = response.readline()
        assert line, 'MJPEG stream ended before the next frame'
        if line.strip() == b'--frame':
            break
    headers = {}
    while True:
        line = response.readline().strip()
        if not line:
            break
        key, value = line.split(b':', 1)
        headers[key.lower()] = value.strip()
    return response.read(int(headers[b'content-length']))


def test_real_http_stream_delivers_repeated_source_frames_and_expires():
    receiver = replay.ReplayReceiver()
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), replay.handler_for(receiver))
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    try:
        receiver.publish(source(), result())
        connection.request('GET', '/inspection.mjpg')
        response = connection.getresponse()
        assert response.status == 200
        assert response.getheader('Content-Type').startswith('multipart/x-mixed-replace')
        assert decoded(next_part(response)).shape == (180, 320, 3)
        # No 150 ms inter-frame guard: each new result can be streamed immediately.
        began = time.monotonic()
        for index in range(2, 12):
            receiver.publish(source(), result(index))
            assert decoded(next_part(response)).shape == (180, 320, 3)
        assert time.monotonic() - began < 1.5
        # Without new metadata, stale boxes must be replaced even without JS.
        assert decoded(next_part(response)).shape == (720, 1280, 3)
    finally:
        receiver.stop.set()
        with receiver.changed:
            receiver.changed.notify_all()
        connection.close()
        server.shutdown()
        server.server_close()


def test_dashboard_proxies_mjpeg_with_receiver_identity_and_separate_slots():
    receiver = replay.ReplayReceiver()
    receiver.publish(source(), result())
    upstream = http.server.ThreadingHTTPServer(('127.0.0.1', 0), replay.handler_for(receiver))
    upstream.daemon_threads = True
    dashboard = proxy.DashboardServer(('127.0.0.1', 0), proxy.ReceiverLocator(upstream.server_port))
    for server in (upstream, dashboard):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    connection = http.client.HTTPConnection('127.0.0.1', dashboard.server_port, timeout=3)
    try:
        connection.request('GET', f'/bridge/inspection.mjpg?receiver_id=explicit-{upstream.server_port}')
        response = connection.getresponse()
        assert response.status == 200
        assert decoded(next_part(response)).shape == (180, 320, 3)
        receiver.publish(source(), result(2))
        assert decoded(next_part(response)).shape == (180, 320, 3)
    finally:
        receiver.stop.set()
        with receiver.changed:
            receiver.changed.notify_all()
        connection.close()
        for server in (dashboard, upstream):
            server.shutdown()
            server.server_close()


def test_candidate_stream_proxy_route_and_no_production_defaults():
    text = (CANDIDATE/'frontend/serve.py').read_text()
    assert "'/inspection.mjpg'" in text
    assert 'default=8091' in text
    assert 'local/candidate-stream-runs' in text
    assert 'default=5120' in (CANDIDATE/'run_coordinate_browser.py').read_text()
    assert "'inspection_stream.py'" in (CANDIDATE/'run_coordinate_browser.py').read_text()


def test_local_replay_rejects_network_source_without_opening_socket():
    import subprocess
    process = subprocess.run([sys.executable, '-B', str(CANDIDATE/'replay_server.py'),
                              '--input', 'rtsp://example/camera'], capture_output=True, text=True)
    assert process.returncode != 0
    assert 'existing LOCAL' in process.stderr
