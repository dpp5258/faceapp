"""Train and export a local, single-class acne detector from reviewed YOLO labels."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', required=True, type=Path, help='YOLO YAML with patient-disjoint train/val/test')
    parser.add_argument('--initial', required=True, type=Path, help='approved local lightweight YOLO11n or YOLOv8n .pt')
    parser.add_argument('--dataset', required=True, help='dataset/version identity for provenance')
    parser.add_argument('--license', required=True, help='reviewed data and weight license / permission reference')
    parser.add_argument('--runs', type=Path, default=Path('temp/acne-training'))
    parser.add_argument('--device', default='cpu')
    parser.add_argument('--epochs', type=int, default=80)
    parser.add_argument('--batch', type=int, default=8)
    args = parser.parse_args()
    if not args.data.is_file() or not args.initial.is_file():
        parser.error('Provide a local dataset manifest and local initial weights.')
    try:
        import yaml
        from ultralytics import YOLO
    except ImportError:
        parser.error('Use an isolated training environment with ultralytics and PyYAML.')
    manifest = yaml.safe_load(args.data.read_text(encoding='utf-8'))
    names = manifest.get('names')
    classes = list(names.values()) if isinstance(names, dict) else names
    if classes != ['acne'] or not all(manifest.get(k) for k in ('train', 'val', 'test')):
        parser.error('Expected one class [acne] and explicit train, val and test sets.')
    args.runs.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(args.initial.resolve()))
    model.train(data=str(args.data.resolve()), imgsz=640, project=str(args.runs.resolve()),
                epochs=args.epochs, batch=args.batch, device=args.device, seed=41,
                hsv_h=.007, hsv_s=.18, hsv_v=.12, mosaic=.15, mixup=0., degrees=7., plots=False)
    trained = YOLO(str(model.trainer.best))
    validation = trained.val(data=str(args.data.resolve()), split='test', imgsz=640, device=args.device, plots=False)
    exported = Path(trained.export(format='onnx', imgsz=640, dynamic=False, nms=False,
                                   simplify=False, opset=17, device='cpu'))
    details = {'target':'acne', 'dataset':args.dataset, 'license':args.license,
               'sha256':hashlib.sha256(exported.read_bytes()).hexdigest(),
               'test_metrics':{name:float(value) for name,value in validation.results_dict.items()}}
    Path(str(exported)+'.json').write_text(json.dumps(details, indent=2), encoding='utf-8')
    print(exported.resolve())


if __name__ == '__main__':
    main()
