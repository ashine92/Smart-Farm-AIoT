# Pineapple Mealybug Wilt Disease Detection — Final Report

Generated: 2026-08-12T22:05:31.409562

## 1. Dataset
- **Source**: Pineapple Leaf Disease Dataset (PLDD) v2
- **Task**: Binary classification (Healthy vs Mealybug Wilt)
- **Valid images**: 1058
- **Class distribution**: {'Pineapple_mealybug_wilt': 539, 'Pineapple_healthy': 519}

## 2. Split Strategy
- Train: 740 | Val: 159 | Test: 159
- Method: Stratified split (seed=42)
- Leakage check: PASSED

## 3. Data Augmentation (Training Only)
- RandomResizedCrop(224), RandomHorizontalFlip, RandomRotation(±15°)
- ColorJitter, RandomAffine, ImageNet normalization

## 4. Training Configuration
- Transfer Learning: Phase 1 (head, 5ep, lr=0.001) + Phase 2 (full, 25ep, lr=0.0001)
- Optimizer: AdamW (wd=0.0001)
- Scheduler: ReduceLROnPlateau
- Early Stopping: patience=5 on val macro F1

## 5. Model Comparison

| Model | Accuracy | Macro F1 | Wilt Recall | Specificity | Params | Size (MB) | Inference (ms) |
|-------|----------|----------|-------------|-------------|--------|-----------|----------------|
| resnet18 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 11,177,538 | 128.03 | 49.71 |
| efficientnet_b0 | 0.9937 | 0.9937 | 1.0000 | 0.9872 | 4,010,110 | 46.29 | 36.58 |
| mobilenetv3_large | 0.9874 | 0.9874 | 0.9877 | 0.9872 | 4,204,594 | 48.41 | 22.37 |

## 6. Best Model: **resnet18**
- Macro F1: 1.0000
- Wilt Recall: 1.0000
- Specificity: 1.0000

## 7. Limitations
- Dataset: ~1000 images from Kerala, India only.
- All images are Sunny/34°C — may not generalize to other conditions.
- No external validation on Vietnamese pineapple images.
- Mock disease detection until model is integrated with MCP tool.

## 8. Recommendations for Edge Deployment
- Use the ONNX model for inference on Raspberry Pi / Edge devices.
- Consider INT8 quantization for further size reduction.
- Collect Vietnamese pineapple images for domain adaptation.