"""Offline-testable region/lighting candidate. No sockets, camera or board imports.

Coordinates in config/results are original camera pixels. Localisation runs only
inside the exit rectangle; an inner entry rectangle gives spatial hysteresis.
No component classification is inferred from pose, colour or occupancy.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from pcb_pose_tracker import PoseTracker
import portable_hybrid_crop as hybrid


def rectangle(value, width, height, name):
    if (not isinstance(value, list) or len(value) != 4 or
            any(type(v) is not int for v in value)):
        raise ValueError(f'{name} must contain four integer pixel coordinates')
    x0, y0, x1, y1 = value
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError(f'{name} outside configured frame or empty')
    return tuple(value)


def contains(quad, bounds):
    q = np.asarray(quad, dtype=np.float64)
    x0, y0, x1, y1 = bounds
    return bool(q.shape == (4, 2) and np.isfinite(q).all() and
                np.all(q[:, 0] >= x0) and np.all(q[:, 0] < x1) and
                np.all(q[:, 1] >= y0) and np.all(q[:, 1] < y1))


def validate_config(config, require_approved=False):
    if config.get('schema_version') != 1:
        raise ValueError('unsupported preprocessing schema')
    if config.get('frame_size') != [1280, 720]:
        raise ValueError('candidate requires the frozen 1280x720 camera geometry')
    if type(config.get('approved_for_trial')) is not bool:
        raise ValueError('approved_for_trial must be boolean')
    if require_approved and not config['approved_for_trial']:
        raise ValueError('draft config: review zone/lighting offline and approve a COPY before board trial')
    region = config['region']
    outer = rectangle(region['exit_xyxy'], 1280, 720, 'exit_xyxy')
    inner = rectangle(region['entry_xyxy'], 1280, 720, 'entry_xyxy')
    if not (outer[0] <= inner[0] < inner[2] <= outer[2] and
            outer[1] <= inner[1] < inner[3] <= outer[3]):
        raise ValueError('entry rectangle must be inside exit rectangle')
    for key, low, high in [('entry_frames', 1, 30), ('min_probe_blue_pixels', 1, 100000)]:
        if type(region.get(key)) is not int or not low <= region[key] <= high:
            raise ValueError(f'invalid {key}')
    gap = region.get('max_gap_seconds')
    if type(gap) not in (int, float) or not np.isfinite(gap) or not 0 < gap <= .5:
        raise ValueError('max_gap_seconds must be positive and at most .5')
    light = config['lighting']
    if light.get('scope') not in ('off', 'localization', 'both'):
        raise ValueError('lighting scope must be off/localization/both')
    gains = np.asarray(light.get('gains_bgr'), dtype=np.float64)
    if gains.shape != (3,) or not np.isfinite(gains).all() or np.any(gains < .5) or np.any(gains > 2.5):
        raise ValueError('gains_bgr must be three finite gains in [.5, 2.5]')
    return config


def load_config(path, require_approved=False):
    return validate_config(json.loads(Path(path).read_text()), require_approved)


class LightingCorrection:
    def __init__(self, config):
        self.scope = config['scope']
        self.gains = np.asarray(config['gains_bgr'], dtype=np.float64)
        values = np.arange(256, dtype=np.float64)[:, None] * self.gains[None, :]
        self.table = np.clip(np.rint(values), 0, 255).astype(np.uint8).reshape(256, 1, 3)

    def apply(self, image):
        if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError('lighting requires uint8 BGR pixels')
        if self.scope == 'off' or np.array_equal(self.gains, [1., 1., 1.]):
            return image
        return cv2.LUT(image, self.table)

    def model_crop(self, crop):
        # Correct actual crop BEFORE letterbox; pad114 remains pad114.
        return self.apply(crop) if self.scope == 'both' else crop


def neutral_reference(image, bounds):
    """Fixed gains from an operator-selected neutral patch, never grey-world.

    Reject dark/clipped/inhomogeneous samples instead of clipping excessive gains.
    The operator is responsible for the patch actually being neutral material.
    """
    h, w = image.shape[:2]
    x0, y0, x1, y1 = rectangle(list(bounds), w, h, 'neutral patch')
    patch = image[y0:y1, x0:x1].reshape(-1, 3).astype(np.float64)
    if len(patch) < 100:
        raise ValueError('neutral patch requires at least100 pixels')
    usable = np.all((patch > 15) & (patch < 245), axis=1)
    if usable.mean() < .95:
        raise ValueError('neutral patch too dark/clipped; need95% usable pixels')
    values = patch[usable]
    median = np.median(values, axis=0)
    if np.any(np.std(values, axis=0) / median > .15):
        raise ValueError('neutral patch is not sufficiently uniform')
    gains = float(np.mean(median)) / median
    if np.any(gains < .5) or np.any(gains > 2.5):
        raise ValueError('required gains exceed safe bounds; improve physical lighting')
    return {'gains_bgr': gains.tolist(), 'patch_xyxy': list(bounds),
            'median_bgr': median.tolist(), 'usable_fraction': float(usable.mean()),
            'image_sha256': hashlib.sha256(image.tobytes()).hexdigest(),
            'warning': 'Operator-selected neutral reference, not proof of model accuracy.'}


class RegionPreprocessor:
    def __init__(self, config, tracker=None):
        self.config = validate_config(config)
        self.region = config['region']
        self.light = LightingCorrection(config['lighting'])
        self.tracker = tracker if tracker is not None else PoseTracker(feature_roi=True)
        self.active = False
        self.pending = 0
        self.pass_id = 0
        self.previous_time = None

    def reset(self):
        self.tracker.clear()
        self.active = False
        self.pending = 0

    def decision(self, status, reason, pose=None, found=None):
        result = {'status': status, 'reason': reason}
        if found:
            offset = np.float32(self.region['exit_xyxy'][:2])
            for key in ('seed_quad', 'crop_quad'):
                result[key] = (np.float32(found[key]) + offset).tolist()
        metadata = dict(pose or {})
        metadata.update(region_state=status, region_pass_id=self.pass_id if self.active else None,
                        entry_xyxy=self.region['entry_xyxy'], exit_xyxy=self.region['exit_xyxy'],
                        lighting_scope=self.light.scope, gains_bgr=self.light.gains.tolist())
        return result, metadata

    def update(self, image, now):
        if image.shape != (720, 1280, 3) or image.dtype != np.uint8:
            self.reset()
            raise ValueError('source frame must be uint8 BGR1280x720')
        if not np.isfinite(now):
            self.reset()
            raise ValueError('frame timestamp must be finite')
        if self.previous_time is not None and not 0 < now - self.previous_time <= self.region['max_gap_seconds']:
            self.reset()
        self.previous_time = now
        x0, y0, x1, y1 = self.region['exit_xyxy']
        local = self.light.apply(image[y0:y1, x0:x1])
        ix0, iy0, ix1, iy1 = self.region['entry_xyxy']
        mask = hybrid.blue_mask(local)
        probe = mask[iy0-y0:iy1-y0, ix0-x0:ix1-x0]
        # Cheap occupancy only when the entry region has no blue evidence.
        if not self.active and np.count_nonzero(probe) < self.region['min_probe_blue_pixels']:
            self.reset()
            return self.decision('outside_region', 'insufficient PCB colour evidence in entry zone')
        # Even a cached optical-flow pose must not hide a second board entering.
        if len(hybrid.colour_seeds(mask)) > 1:
            self.reset()
            return self.decision('unknown', 'multiple plausible PCB substrates inside inspection region')
        found, pose = self.tracker.update(local, now)
        if found['status'] != 'located':
            self.reset()
            return self.decision('unknown', found.get('reason', 'localization failed'), pose)
        global_seed = np.float32(found['seed_quad']) + [x0, y0]
        global_crop = np.float32(found['crop_quad']) + [x0, y0]
        # Require the COMPLETE padded crop inside the zone and camera. Never clip.
        target = self.region['exit_xyxy'] if self.active else self.region['entry_xyxy']
        if not contains(global_crop, target) or not contains(global_seed, target):
            self.reset()
            return self.decision('outside_region', 'PCB/crop not fully contained in eligible zone', pose)
        if not self.active:
            self.pending += 1
            if self.pending < self.region['entry_frames']:
                return self.decision('entering_region', 'waiting for consecutive contained frames', pose)
            self.active = True
            self.pass_id += 1
        return self.decision('located', None, pose, found)


class InspectionMetrics:
    """Explicit counts; outside/UNKNOWN loops are never counted as model calls."""
    def __init__(self, started):
        self.started = started
        self.loops = 0
        self.model_calls = 0
        self.status_counts = {}

    def record(self, status, model_called, now):
        self.loops += 1
        self.model_calls += int(model_called)
        self.status_counts[status] = self.status_counts.get(status, 0) + 1
        elapsed = max(0.001, now - self.started)
        return {'elapsed_seconds': elapsed, 'processing_iterations': self.loops,
                'model_calls': self.model_calls, 'processing_iterations_per_second': self.loops / elapsed,
                'model_calls_per_second': self.model_calls / elapsed,
                'status_counts': dict(self.status_counts)}
