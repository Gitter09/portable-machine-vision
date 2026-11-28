"""Hash-seal/verify this isolated candidate only; never modifies production selectors."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT/'MANIFEST.json'
REPO = ROOT.parents[1]


def frozen_dependencies():
    package = REPO/'deployment/portable-v1'
    manifest = package/'MANIFEST.json'
    files = json.loads(manifest.read_text())['files']
    return {'deployment/portable-v1/'+name:sha for name,sha in files.items()} | {
        'deployment/portable-v1/MANIFEST.json':hashlib.sha256(manifest.read_bytes()).hexdigest()}


def inventory():
    files = {}
    for path in sorted(ROOT.rglob('*')):
        if '__pycache__' in path.parts or path == MANIFEST or path.suffix == '.pyc':
            continue
        if path.is_symlink():
            raise ValueError('candidate symlinks are forbidden: '+str(path))
        if path.is_file():
            files[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def verify_payload():
    manifest = json.loads(MANIFEST.read_text())
    expected = manifest['files']
    actual = inventory()
    if actual != expected:
        changed = sorted(key for key in actual.keys() | expected.keys() if actual.get(key) != expected.get(key))
        raise ValueError('candidate inventory differs: '+', '.join(changed))
    for name,sha in manifest['read_only_dependencies'].items():
        path = (REPO/name).resolve()
        if not path.is_relative_to(REPO) or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError('frozen read-only dependency differs: '+name)
    return len(actual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seal',action='store_true',help='create a NEW candidate manifest, refuses overwrite')
    args = parser.parse_args()
    if args.seal:
        with MANIFEST.open('x') as stream:
            json.dump({'schema_version':1,'candidate':'region-lighting-v2','status':'site-reviewed offline; guarded live trial and physical/native acceptance pending',
                       'files':inventory(),'read_only_dependencies':frozen_dependencies()},stream,indent=2)
    print('Verified',verify_payload(),'isolated candidate files; production unchanged.')


if __name__ == '__main__':
    main()
