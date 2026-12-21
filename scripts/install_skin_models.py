"""Install the two pinned ONNX files locally. Never fetch models during a request."""
from __future__ import annotations

import hashlib
import json
import tempfile
from http.client import IncompleteRead
from pathlib import Path
from urllib.request import Request, urlopen


LOCAL = Path(__file__).resolve().parents[1] / 'features/model_assets/local'
REPO = 'https://huggingface.co/mufasabrownie/glowlytics-skin-models'
REVISION = 'a1bbdb624b6045bdb1503050c56045728f2efaf0'
ACNE_SHA = 'de7b25f3d1e2af69ee18f2b55cb6d93edf3c8dd29662a1c64cf8d903c3fa8526'
PARSER_SHA = '4054872cbc2e7a3c3c7249ecc5339ea3ee0781df20bf6a9210ba2cd26d42c04a'
PARSER_URL = 'https://github.com/yakhyo/face-parsing/releases/download/weights/segformer_b0.onnx'
MANIFEST = {
    'target': 'acne',
    'model': 'Glowlytics YOLOv8s',
    'source': f'{REPO}/tree/{REVISION}',
    'sha256': ACNE_SHA,
    'dataset': 'acne_unified (publisher reports 1843 images, 18717 boxes, original sources unspecified)',
    'license': 'ONNX metadata: AGPL-3.0, model card: MIT. Review before redistribution.',
}


def fetch_model(target: Path, url: str, sha256: str, size: int) -> None:
    """Verify before publishing and never overwrite a different local model."""
    if target.exists():
        if target.stat().st_size != size or hashlib.sha256(target.read_bytes()).hexdigest() != sha256:
            raise ValueError(f'{target} already exists with different contents. No changes made to it.')
        return

    out = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    temp = Path(out.name)
    try:
        with out:
            for attempt in range(3):
                offset = out.tell()
                request = Request(url, headers={'Range': f'bytes={offset}-'} if offset else {})
                try:
                    with urlopen(request, timeout=60) as response:
                        if offset and response.status != 206:  # Server ignored Range.
                            out.seek(0)
                            out.truncate()
                        for chunk in iter(lambda: response.read(1024 * 1024), b''):
                            if out.tell() + len(chunk) > size:
                                raise ValueError(f'{target.name} exceeds expected size')
                            out.write(chunk)
                except (IncompleteRead, ConnectionError, TimeoutError):
                    if attempt == 2:
                        raise
                if out.tell() == size or not url.startswith('https://'):
                    break
        if temp.stat().st_size != size or hashlib.sha256(temp.read_bytes()).hexdigest() != sha256:
            raise ValueError(f'{target.name} failed size or SHA-256 verification')
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def main():
    LOCAL.mkdir(parents=True, exist_ok=True)
    model = LOCAL / 'acne_detector.onnx'
    manifest = model.with_suffix('.onnx.json')
    if manifest.exists() and json.loads(manifest.read_text(encoding='utf-8')) != MANIFEST:
        raise ValueError(f'{manifest} already exists with different metadata')
    fetch_model(model, f'{REPO}/resolve/{REVISION}/{model.name}', ACNE_SHA, 44_745_921)
    if not manifest.exists():
        manifest.write_text(json.dumps(MANIFEST, indent=2) + '\n', encoding='utf-8')
    print('Verified Glowlytics YOLOv8s. See model metadata and documentation for licensing.')
    fetch_model(LOCAL / 'segformer_b0.onnx', PARSER_URL, PARSER_SHA, 15_708_210)
    print('Verified SegFormer-B0. For non-commercial research only.')
    print('Add these settings to .env and restart the backend:')
    print('SKINSCOPE_ACNE_ONNX=features/model_assets/local/acne_detector.onnx')
    print('SKINSCOPE_ACNE_CONFIDENCE=0.25')
    print('SKINSCOPE_FACE_PARSER_ONNX=features/model_assets/local/segformer_b0.onnx')
    print(f'SKINSCOPE_FACE_PARSER_SHA256={PARSER_SHA}')


if __name__ == '__main__':
    main()
