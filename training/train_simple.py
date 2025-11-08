#!/usr/bin/env python3
"""
Basic YOLOv8-Segmentation Training Script
==========================================
"""

import argparse
import json
from pathlib import Path
from typing import Dict, List
import numpy as np
import cv2
from scipy.optimize import linear_sum_assignment

try:
    from ultralytics import YOLO
except ImportError:
    print("❌ ultralytics is not installed: pip install ultralytics")
    exit(1)


def calculate_iou(box1: List[float], box2: List[float]) -> float:
    """Calculate IoU between two bounding boxes"""
    x1_min, y1_min, x1_max, y1_max = box1
    x2_min, y2_min, x2_max, y2_max = box2
    
    inter_x_min = max(x1_min, x2_min)
    inter_y_min = max(y1_min, y2_min)
    inter_x_max = min(x1_max, x2_max)
    inter_y_max = min(y1_max, y2_max)
    
    if inter_x_max <= inter_x_min or inter_y_max <= inter_y_min:
        return 0.0
    
    inter_area = (inter_x_max - inter_x_min) * (inter_y_max - inter_y_min)
    box1_area = (x1_max - x1_min) * (y1_max - y1_min)
    box2_area = (x2_max - x2_min) * (y2_max - y2_min)
    union_area = box1_area + box2_area - inter_area
    
    return inter_area / union_area if union_area > 0 else 0.0


def extract_centroid_radius(bbox: List[float]) -> tuple:
    """Extract centroid and radius from bounding box"""
    x1, y1, x2, y2 = bbox
    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0
    radius = ((x2 - x1) + (y2 - y1)) / 4.0
    return (cx, cy), radius


def calculate_simple_metrics(pred_boxes: List, gt_boxes: List) -> Dict:
    """
    Calculate simple circle metrics
    
    Only the 3 most important metrics:
    1. Detection Accuracy (how many circles were found)
    2. Radius Error (radius error)
    3. Centroid Error (centroid point error)
    """
    num_pred = len(pred_boxes)
    num_gt = len(gt_boxes)
    
    # Edge cases
    if num_pred == 0 and num_gt == 0:
        return {'accuracy': 1.0, 'radius_error': 0.0, 'centroid_error': 0.0}
    
    if num_pred == 0:
        return {'accuracy': 0.0, 'radius_error': float('inf'), 'centroid_error': float('inf')}
    
    if num_gt == 0:
        return {'accuracy': 0.0, 'radius_error': float('inf'), 'centroid_error': float('inf')}
    
    # Create IoU matrix
    iou_matrix = np.zeros((num_pred, num_gt))
    for i, pred_box in enumerate(pred_boxes):
        for j, gt_box in enumerate(gt_boxes):
            iou_matrix[i, j] = calculate_iou(pred_box, gt_box)
    
    # Match using Hungarian algorithm
    cost_matrix = -iou_matrix
    pred_indices, gt_indices = linear_sum_assignment(cost_matrix)
    
    # Match pairs with IoU > 0.5
    matched_pairs = []
    for pred_idx, gt_idx in zip(pred_indices, gt_indices):
        if iou_matrix[pred_idx, gt_idx] >= 0.5:
            matched_pairs.append((pred_idx, gt_idx))
    
    # Calculate metrics
    num_matched = len(matched_pairs)
    accuracy = num_matched / num_gt
    
    radius_errors = []
    centroid_errors = []
    
    for pred_idx, gt_idx in matched_pairs:
        pred_centroid, pred_radius = extract_centroid_radius(pred_boxes[pred_idx])
        gt_centroid, gt_radius = extract_centroid_radius(gt_boxes[gt_idx])
        
        # Radius error
        radius_errors.append(abs(pred_radius - gt_radius))
        
        # Centroid error
        centroid_error = np.sqrt(
            (pred_centroid[0] - gt_centroid[0])**2 + 
            (pred_centroid[1] - gt_centroid[1])**2
        )
        centroid_errors.append(centroid_error)
    
    return {
        'accuracy': float(accuracy),
        'radius_error': float(np.mean(radius_errors)) if radius_errors else float('inf'),
        'centroid_error': float(np.mean(centroid_errors)) if centroid_errors else float('inf'),
        'matched': num_matched,
        'total_gt': num_gt,
        'total_pred': num_pred
    }


def evaluate_model(model_path: str, dataset_yaml: str, dataset_dir: str, split: str = 'val'):
    """Evaluate model and calculate simple metrics"""
    print(f"\n{'='*60}")
    print(f"Model Evaluation: {split}")
    print(f"{'='*60}\n")
    
    # Load model
    model = YOLO(model_path)
    
    # Run YOLO validation
    results = model.val(data=dataset_yaml, split=split, verbose=False)
    
    # YOLO metrics
    print(f"📊 YOLO Metrics:")
    print(f"  Box mAP50: {results.box.map50:.4f}")
    print(f"  Mask mAP50: {results.seg.map50:.4f}")
    print(f"  Precision: {results.box.mp:.4f}")
    print(f"  Recall: {results.box.mr:.4f}")
    
    # Load ground truth
    dataset_path = Path(dataset_dir)
    annotations_file = dataset_path / split / 'annotations' / '_annotations.coco.json'
    images_dir = dataset_path / split / 'images'
    
    if not annotations_file.exists():
        print(f"\n⚠️  Ground truth not found: {annotations_file}")
        print(f"   Circle metrics cannot be calculated.")
        return results
    
    # Load ground truth data
    with open(annotations_file) as f:
        gt_data = json.load(f)
    
    # Image ID -> annotations mapping
    gt_by_image = {}
    for img in gt_data['images']:
        gt_by_image[img['file_name']] = [
            ann for ann in gt_data['annotations']
            if ann['image_id'] == img['id']
        ]
    
    # Make predictions for each image and calculate metrics
    all_metrics = []
    image_files = sorted(list(images_dir.glob('*.jpg')) + list(images_dir.glob('*.png')))
    
    print(f"\n📊 Calculating Circle Metrics...")
    print(f"   Processing {len(image_files)} images...")
    
    processed = 0
    for img_path in image_files:
        processed += 1
        if processed % 10 == 0:
            print(f"   Processing: {processed}/{len(image_files)}")
        # Make prediction
        pred_results = model.predict(str(img_path), conf=0.25, iou=0.45, verbose=False)[0]
        
        # Get ground truth annotations
        gt_annotations = gt_by_image.get(img_path.name, [])
        
        # Extract bounding boxes
        pred_boxes = []
        if pred_results.boxes is not None:
            boxes = pred_results.boxes.data.cpu().numpy()
            for box in boxes:
                x1, y1, x2, y2 = box[:4]
                pred_boxes.append([float(x1), float(y1), float(x2), float(y2)])
        
        gt_boxes = []
        for ann in gt_annotations:
            bbox = ann['bbox']  # [x, y, w, h]
            gt_boxes.append([bbox[0], bbox[1], bbox[0] + bbox[2], bbox[1] + bbox[3]])
        
        # Calculate metrics
        if pred_boxes or gt_boxes:
            metrics = calculate_simple_metrics(pred_boxes, gt_boxes)
            all_metrics.append(metrics)
    
    # Calculate average metrics
    if all_metrics:
        avg_accuracy = np.mean([m['accuracy'] for m in all_metrics if m['accuracy'] != float('inf')])
        avg_radius_error = np.mean([m['radius_error'] for m in all_metrics if m['radius_error'] != float('inf')])
        avg_centroid_error = np.mean([m['centroid_error'] for m in all_metrics if m['centroid_error'] != float('inf')])
        
        print(f"\n📊 Circle Metrics:")
        print(f"  Detection Accuracy: {avg_accuracy:.4f} ({avg_accuracy*100:.1f}%)")
        if avg_radius_error != float('inf'):
            print(f"  Radius Error: {avg_radius_error:.2f} pixels")
        else:
            print(f"  Radius Error: - (no matches)")
        if avg_centroid_error != float('inf'):
            print(f"  Centroid Error: {avg_centroid_error:.2f} pixels")
        else:
            print(f"  Centroid Error: - (no matches)")
    else:
        print(f"\n⚠️  Metrics could not be calculated (no images found)")
    
    return results


def train_model(
    dataset_yaml: str,
    model_size: str = 'n',
    epochs: int = 100,
    batch_size: int = 16,
    imgsz: int = 640,
    device: str = '0'
):
    """Train the model"""
    print(f"\n{'='*60}")
    print(f"Model Training Starting")
    print(f"{'='*60}\n")
    print(f"Model: YOLOv8{model_size}-seg")
    print(f"Epochs: {epochs}")
    print(f"Batch Size: {batch_size}")
    print(f"Image Size: {imgsz}")
    print(f"Device: {device}\n")
    
    # Load model
    model = YOLO(f'yolov8{model_size}-seg.pt')
    
    # Train
    results = model.train(
        data=dataset_yaml,
        epochs=epochs,
        batch=batch_size,
        imgsz=imgsz,
        device=device,
        project='runs',
        name='train',
        save=True,
        plots=True
    )
    
    # Model path
    model_path = Path('runs') / 'train' / 'weights' / 'best.pt'
    if not model_path.exists():
        # Find latest train directory
        train_dirs = sorted([d for d in Path('runs').glob('train*') if d.is_dir()], 
                           key=lambda x: x.stat().st_mtime, reverse=True)
        if train_dirs:
            model_path = train_dirs[0] / 'weights' / 'best.pt'
    
    print(f"\n✅ Training completed!")
    print(f"📁 Model: {model_path}")
    
    return str(model_path)


def main():
    parser = argparse.ArgumentParser(description='Simple YOLOv8-Seg Training')
    
    parser.add_argument('--dataset-dir', type=str, default='../data/v1',
                       help='Dataset directory (should contain train/val/test)')
    parser.add_argument('--model-size', type=str, default='n', 
                       choices=['n', 's', 'm', 'l', 'x'],
                       help='Model size (n=nano, s=small, m=medium, l=large, x=xlarge)')
    parser.add_argument('--epochs', type=int, default=100, help='Number of epochs')
    parser.add_argument('--batch-size', type=int, default=16, help='Batch size')
    parser.add_argument('--imgsz', type=int, default=640, help='Image size')
    parser.add_argument('--device', type=str, default='0', help='Device (0=GPU, cpu=CPU)')
    parser.add_argument('--skip-train', action='store_true', help='Skip training, only evaluate')
    parser.add_argument('--weights', type=str, help='Model path for evaluation')
    
    args = parser.parse_args()
    
    # Check dataset YAML
    dataset_dir = Path(args.dataset_dir)
    dataset_yaml = dataset_dir / 'preprocessed' / 'dataset.yaml'
    
    if not dataset_yaml.exists():
        print(f"❌ Dataset YAML not found: {dataset_yaml}")
        print("   You need to prepare the dataset first.")
        return
    
    # Training
    if not args.skip_train:
        model_path = train_model(
            dataset_yaml=str(dataset_yaml),
            model_size=args.model_size,
            epochs=args.epochs,
            batch_size=args.batch_size,
            imgsz=args.imgsz,
            device=args.device
        )
    else:
        model_path = args.weights
        if not model_path or not Path(model_path).exists():
            print(f"❌ Model not found: {model_path}")
            return
    
    # Evaluation
    print(f"\n{'='*60}")
    print("Evaluation Starting")
    print(f"{'='*60}\n")
    
    evaluate_model(model_path, str(dataset_yaml), str(dataset_dir), split='val')
    evaluate_model(model_path, str(dataset_yaml), str(dataset_dir), split='test')
    
    print(f"\n✅ All operations completed!")


if __name__ == '__main__':
    main()

