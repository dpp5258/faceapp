"""Build local native-pixel YOLO tiles from the two official ACNE04 archives."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import random
import tarfile
import xml.etree.ElementTree as ET

import cv2
import numpy as np

TILE = 640


def load_annotations(archive, fold):
    boxes, splits = {}, {}
    for member in archive.getmembers():
        path = Path(member.name)
        if path.suffix == '.xml':
            root = ET.parse(archive.extractfile(member))
            size = tuple(int(root.findtext('size/' + key)) for key in ('width', 'height'))
            points = [tuple(int(box.findtext(key)) for key in ('xmin', 'ymin', 'xmax', 'ymax'))
                      for box in root.findall('object/bndbox')]
            boxes[path.stem] = size, points
        elif path.name in (f'NNEW_trainval_{fold}.txt', f'NNEW_test_{fold}.txt'):
            key = path.name.split('_')[1]
            lines = io.TextIOWrapper(archive.extractfile(member), encoding='utf-8')
            entries = {}
            for line in lines:
                if line.strip():
                    name, severity, *_ = line.split()
                    entries[Path(name).stem] = int(severity)
            splits[key] = entries
    if set(splits) != {'trainval', 'test'} or splits['trainval'].keys() & splits['test'].keys():
        raise ValueError('Official fold is missing or overlaps')
    return boxes, splits


def split_sources(splits, limits, seed):
    selected = {}
    rng = random.Random(seed)
    for severity in sorted(set(splits['trainval'].values())):
        cohort = [name for name, grade in sorted(splits['trainval'].items()) if grade == severity]
        rng.shuffle(cohort)
        boundary = max(1, round(len(cohort) * .15))
        for split, names in (('val', cohort[:boundary]), ('train', cohort[boundary:]),
                             ('test', [name for name, grade in sorted(splits['test'].items()) if grade == severity])):
            rng.shuffle(names)
            keep = limits.get(split)
            for name in names[:keep]:
                selected[name] = split
    return selected


def tiles_for_photo(image, boxes, seed):
    height, width = image.shape[:2]
    if min(width, height) < TILE:
        return
    points = [(x1, y1, x2, y2) for x1, y1, x2, y2 in boxes
              if 0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height]
    rng = random.Random(seed)
    centers_x = [(a + c) / 2 for a, _, c, _ in points]
    order = list(range(len(points)))
    rng.shuffle(order)
    covered = set()
    for index in order:
        if index in covered:
            continue
        center_x = centers_x[index]
        _, y1, _, y2 = points[index]
        left = int(np.clip(center_x - TILE / 2 + rng.randint(-128, 128), 0, width - TILE))
        top = int(np.clip((y1 + y2) / 2 - TILE / 2 + rng.randint(-128, 128), 0, height - TILE))
        right, bottom = left + TILE, top + TILE
        rows = []
        for i, (x1, y1, x2, y2) in enumerate(points):
            if not (left <= centers_x[i] < right and top <= (y1 + y2) / 2 < bottom):
                continue
            covered.add(i)
            x1, x2 = max(x1, left) - left, min(x2, right) - left
            y1, y2 = max(y1, top) - top, min(y2, bottom) - top
            rows.append('0 %.7f %.7f %.7f %.7f' % (
                (x1 + x2) / (2 * TILE), (y1 + y2) / (2 * TILE), (x2 - x1) / TILE, (y2 - y1) / TILE))
        if rows:
            yield left, top, image[top:bottom, left:right], rows


def prepare(photo_archive, detection_archive, output, fold, limits, tile_limit, seed):
    output.mkdir(parents=True, exist_ok=False)
    with tarfile.open(detection_archive) as archive:
        boxes, splits = load_annotations(archive, fold)
    collected, skipped, digests = [], [], set()
    for split in ('train', 'val', 'test'):
        for kind in ('images', 'labels'):
            (output / kind / split).mkdir(parents=True)
    with tarfile.open(photo_archive) as archive:
        originals = {Path(member.name).stem: member for member in archive.getmembers()
                     if member.isfile() and Path(member.name).suffix.lower() in ('.jpg', '.jpeg')}
        available = {name: {key: grade for key, grade in members.items() if key in originals and key in boxes}
                     for name, members in splits.items()}
        selected = split_sources(available, limits, seed)
        for name, split in sorted(selected.items()):
            raw = archive.extractfile(originals[name]).read()
            digest = hashlib.sha256(raw).hexdigest()
            if digest in digests:
                skipped.append([name, 'duplicate source file'])
                continue
            digests.add(digest)
            size, targets = boxes[name]
            photo = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
            if photo is None or photo.shape[1::-1] != size:
                skipped.append([name, 'raw image size differs from VOC annotation'])
                continue
            used = []
            for i, (x, y, image, rows) in enumerate(tiles_for_photo(photo, targets, int(digest[:8], 16) ^ seed)):
                if tile_limit and i >= tile_limit:
                    break
                key = f'{name}-{i:02d}'
                if not cv2.imwrite(str(output / 'images' / split / (key + '.jpg')), image, [cv2.IMWRITE_JPEG_QUALITY, 95]):
                    raise OSError(f'Cannot write tile {key}')
                (output / 'labels' / split / (key + '.txt')).write_text('\n'.join(rows) + '\n', encoding='ascii')
                used.append({'xy': [x, y], 'boxes': len(rows)})
            if used:
                collected.append({'source': name, 'sha256': digest, 'split': split, 'tiles': used})
            else:
                skipped.append([name, 'no usable labelled tiles'])

    summary = {}
    for split in ('train', 'val', 'test'):
        records = [record for record in collected if record['split'] == split]
        summary[split] = {'photos': len(records), 'tiles': sum(len(record['tiles']) for record in records),
                          'boxes': sum(tile['boxes'] for record in records for tile in record['tiles'])}
    (output / 'provenance.json').write_text(json.dumps(
        {'fold': fold, 'seed': seed, 'summary': summary, 'records': collected, 'skipped': skipped,
         'unavailable_sources': {key: len(splits[key]) - len(available[key]) for key in splits}},
        indent=2), encoding='utf-8')
    if any(not row['tiles'] for row in summary.values()):
        raise ValueError(f'Every split requires labelled tiles: {summary}')
    (output / 'dataset.yaml').write_text(
        'path: ' + json.dumps(output.resolve().as_posix(), ensure_ascii=False)
        + '\ntrain: images/train\nval: images/val\ntest: images/test\nnames: [acne]\n', encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--photos', type=Path, required=True, help='Official Classification.tar')
    parser.add_argument('--detections', type=Path, required=True, help='Official Detection.tar')
    parser.add_argument('--output', type=Path, required=True, help='A new private output directory')
    parser.add_argument('--fold', type=int, choices=range(5), default=0)
    parser.add_argument('--seed', type=int, default=41)
    parser.add_argument('--per-grade', type=int, nargs=3, metavar=('TRAIN', 'VAL', 'TEST'))
    parser.add_argument('--max-tiles', type=int, default=0, help='Maximum tiles per photo, zero for all')
    args = parser.parse_args()
    if args.max_tiles < 0 or args.per_grade and min(args.per_grade) < 1:
        parser.error('Provide positive sample limits or keep the defaults')
    limits = dict(zip(('train', 'val', 'test'), args.per_grade or (None, None, None)))
    print(json.dumps(prepare(args.photos, args.detections, args.output, args.fold,
                             limits, args.max_tiles, args.seed), indent=2))


if __name__ == '__main__':
    main()
