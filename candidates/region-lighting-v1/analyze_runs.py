"""Read completed LOCAL run records; distinguish loop, model, receiver and UI rates."""
import argparse
import collections
import json
from pathlib import Path
import statistics


def analyze(directory):
    worker_path = directory/'worker.json'
    if not worker_path.is_file():
        raise ValueError('completed worker.json required; do not infer throughput from a live partial run')
    worker = json.loads(worker_path.read_text())
    elapsed = worker['elapsed_seconds']
    if elapsed <= 0:
        raise ValueError('invalid worker duration')
    reasons = collections.Counter()
    stages = collections.defaultdict(list)
    with (directory/'frames.jsonl').open() as stream:
        for line in stream:
            row = json.loads(line)
            reasons[row.get('crop_reason') or row['crop_status']] += 1
            if row['crop_status'] == 'located':
                for name,value in row.get('stages_ms',{}).items():
                    stages[name].append(value)
    receiver_path = directory/'receiver.json'
    receiver = json.loads(receiver_path.read_text()) if receiver_path.is_file() else {}
    return {'run':directory.name,'elapsed_seconds':elapsed,
            'processing_iterations_per_second':worker.get('processing_iterations',worker.get('inference_frames',0))/elapsed,
            'actual_model_calls_per_second':worker.get('model_calls',worker['located'])/elapsed,
            'model_calls':worker.get('model_calls',worker['located']),
            'crop_reasons':dict(reasons),
            'located_stage_mean_ms':{key:statistics.mean(values) for key,values in stages.items()},
            'receiver_camera_fps':receiver.get('decoded_arrival_fps'),
            'receiver_metadata_results':receiver.get('metadata_results'),
            'receiver_exact_matches_at_arrival':receiver.get('matched_at_arrival'),
            'receiver_rtp_gaps':receiver.get('rtp_sequence_gaps'),
            'note':'Historical inference_fps includes UNKNOWN loops. Original summit browser150ms post-fetch delay caps display below6.67/s, independent of actual model rate.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',type=Path,nargs='+')
    parser.add_argument('--output',type=Path,help='optional NEW report file; no overwrite')
    args = parser.parse_args()
    reports = [analyze(path) for path in args.runs]
    text = json.dumps(reports,indent=2)
    if args.output:
        with args.output.open('x') as stream:
            stream.write(text+'\n')
    print(text)


if __name__ == '__main__':
    main()
