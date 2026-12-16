"""Train and export a local, single-class acne detector from reviewed YOLO labels."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', required=True, type=Path, help='YOLO YAML with patient-disjoint train/val/test')
    parser.add_argument('--initial', required=True, type=Path,
                        help='Local YOLO11n or YOLOv8n .pt, or a local model YAML for validation only')
    parser.add_argument('--dataset', required=True, help='dataset/version identity for provenance')
    parser.add_argument('--license', required=True, help='reviewed data and weight license / permission reference')
    parser.add_argument('--runs', type=Path, default=Path('temp/acne-training'))
    parser.add_argument('--device', default='cpu')
    parser.add_argument('--epochs', type=int, default=80)
    parser.add_argument('--batch', type=int, default=8)
    parser.add_argument('--train-imgsz', type=int, default=640, help='Use 640 for release training')
    parser.add_argument('--workers', type=int, default=0, help='Dataloader processes (0 avoids Windows spawn overhead)')
    parser.add_argument('--validation-only-export', action='store_true',
                        help='Mark small research runs as unsuitable for the running service')
    args = parser.parse_args()
    if not args.data.is_file() or not args.initial.is_file():
        parser.error('Provide a local dataset manifest and local initial weights.')
    if args.initial.suffix != '.pt' and not (args.validation_only_export and args.initial.suffix == '.yaml'):
        parser.error('Model YAML is supported only for a validation-only export.')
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
    model.train(data=str(args.data.resolve()), imgsz=args.train_imgsz, project=str(args.runs.resolve()),
                epochs=args.epochs, batch=args.batch, workers=args.workers, device=args.device, seed=41,
                pretrained=args.initial.suffix == '.pt',
                hsv_h=.007, hsv_s=.18, hsv_v=.12, mosaic=.15, mixup=0., degrees=7., plots=False)
    trained = YOLO(str(model.trainer.best))
    validation = trained.val(data=str(args.data.resolve()), split='test', imgsz=640,
                             workers=args.workers, device=args.device, plots=False)
    exported = Path(trained.export(format='onnx', imgsz=640, dynamic=False, nms=False,
                                   simplify=False, opset=17, device='cpu'))
    details = {'target':'acne', 'dataset':args.dataset, 'license':args.license,
               'sha256':hashlib.sha256(exported.read_bytes()).hexdigest(),
               'validation_only': args.validation_only_export,
               'training': {'initialized_from': args.initial.name, 'epochs': args.epochs,
                            'image_size': args.train_imgsz, 'device': args.device},
               'test_metrics':{name:float(value) for name,value in validation.results_dict.items()}}
    Path(str(exported)+'.json').write_text(json.dumps(details, indent=2), encoding='utf-8')
    print(exported.resolve())


if __name__ == '__main__':
    main()
