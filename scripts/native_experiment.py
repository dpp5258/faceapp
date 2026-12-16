"""Reproducible CPU experiment on a locally supplied image and controlled perturbations."""
from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from features.skin_analysis import acne_visual, native_features, native_skin
from services import assessment_service, spatial_comparison


def peak_memory_mb():
    if sys.platform == 'win32':
        import ctypes
        import ctypes.wintypes

        class Counters(ctypes.Structure):
            _fields_ = [('cb', ctypes.wintypes.DWORD), ('faults', ctypes.wintypes.DWORD),
                        ('peak', ctypes.c_size_t), *[(f'field{i}', ctypes.c_size_t) for i in range(7)]]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        current_process = ctypes.windll.kernel32.GetCurrentProcess
        current_process.restype = ctypes.wintypes.HANDLE
        query = ctypes.windll.psapi.GetProcessMemoryInfo
        query.argtypes = [ctypes.wintypes.HANDLE, ctypes.POINTER(Counters), ctypes.wintypes.DWORD]
        return round(counters.peak / (1024**2), 1) if query(current_process(), ctypes.byref(counters), counters.cb) else None
    import resource
    unit = 1024**2 if sys.platform == 'darwin' else 1024
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / unit, 1)


def run(name, image, reference=None):
    start = perf_counter()
    baseline = assessment_service.score(image)
    old = acne_visual.build(baseline['image'], baseline['region_mask'], baseline['landmarks'])
    old_count = sum(len(region['spots']) for region in old['regions'].values()) if old else None
    metadata, _ = native_features.measure(image, baseline['image'], baseline['region_mask'], baseline['landmarks'], save=False)
    q = metadata['quality']
    all_features = metadata['regions'].get('all', {})
    _, registration = spatial_comparison.register(reference, np.asarray(metadata['landmarks']))
    result = {'case':name, 'input_size':list(image.shape[1::-1]), 'detector_size':metadata['detection_size'],
              'baseline_score':baseline['scores']['skin_score'], 'baseline_points':old_count,
              'native_candidates':all_features.get('acne', {}).get('count'),
              'relative_redness_area_pct':all_features.get('redness', {}).get('area_percent'),
              'native_pore_candidates':all_features.get('pore', {}).get('count'),
              'native_effective_pixels':all_features.get('effective_pixels'),
              'face_width':q['face_width'], 'focus':q['focus'], 'light_delta':q['cheek_light_delta'],
              'mask_source':q['mask_source'], 'geometry_mask_retained':q['skin_coverage'],
              'gates':{metric:q[metric]['reasons'] for metric in ('acne','redness','pore','pigment','comparison')},
              'registration':registration if reference is not None else None,
              'seconds':round(perf_counter()-start, 3), 'process_peak_rss_mib':peak_memory_mb()}
    return result, np.asarray(metadata['landmarks'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    image = assessment_service.load_image(args.image)
    own, anchors = run('original', image)
    cases = [
        ('repeat-identical', image),
        ('downsample-45pct', cv2.resize(image, None, fx=.45, fy=.45, interpolation=cv2.INTER_AREA)),
        ('gaussian-blur-8px', cv2.GaussianBlur(image, (0, 0), 8)),
        ('exposure-65pct', cv2.convertScaleAbs(image, alpha=.65)),
        ('rotate-7deg-scale-90pct', cv2.warpAffine(image, cv2.getRotationMatrix2D(
            (image.shape[1]/2, image.shape[0]/2), 7, .9), image.shape[1::-1], borderMode=cv2.BORDER_REFLECT_101)),
    ]
    result = {'environment':{'system':platform.platform(), 'opencv':cv2.__version__}, 'cases':[own]}
    for name, candidate in cases:
        result['cases'].append(run(name, candidate, anchors)[0])
    normalized, _ = assessment_service.prepare_image(image)
    result['cases'].append(run('normalized-1200-input', normalized, anchors)[0])
    with patch.object(native_skin, '_near_eye_occluders', side_effect=lambda image, labels, *args:
                      np.zeros(labels.shape, np.uint8)):
        result['cases'].append(run('without-frame-filter', image, anchors)[0])
    data = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(data + '\n', encoding='utf-8')
    else:
        print(data)


if __name__ == '__main__':
    main()
