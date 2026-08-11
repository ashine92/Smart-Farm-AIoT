# Pineapple Mealybug Wilt Disease Detection

Binary classification: **Healthy (0)** vs **Mealybug Wilt (1)**

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Open the notebook and run all cells
jupyter notebook train.ipynb
```

## Pipeline (14 Sections in train.ipynb)

| # | Section | Output |
|---|---------|--------|
| 1 | Setup & Configuration | Device detection, seed |
| 2 | Dataset Audit | `outputs/dataset_audit.json` |
| 3 | Stratified Split (70/15/15) | `outputs/splits/*.csv` |
| 4 | Transforms & DataLoader | On-the-fly augmentation |
| 5 | Model Definitions | ResNet18, EfficientNet-B0, MobileNetV3 |
| 6 | Training Engine | 2-phase transfer learning, early stopping |
| 7-9 | Train All Models | `outputs/<model>/checkpoints/` |
| 10 | Evaluation & Visualization | Confusion matrices, training curves |
| 11 | Error Analysis | FP/FN grids |
| 12 | Model Comparison | `outputs/model_comparison.csv` |
| 13 | ONNX Export | `outputs/<model>/export/model.onnx` |
| 14 | Grad-CAM & Report | `outputs/final_report.md` |

## Dataset

- **Source**: Pineapple Leaf Disease Dataset (PLDD) v2
- **Classes used**: Healthy (519) + Mealybug Wilt (539) = 1058 images
- **Location**: `dataset/Pineapple Leaf Disease Dataset for Deep Learning-B/`

## Output Structure

```
outputs/
├── dataset_audit.json
├── model_comparison.csv
├── inference_benchmark.csv
├── final_report.md
├── splits/
│   ├── train.csv
│   ├── val.csv
│   └── test.csv
├── resnet18/
│   ├── checkpoints/  (best.pt, last.pt)
│   ├── figures/       (confusion matrix, training curves, error grids)
│   ├── reports/       (classification_report.txt)
│   ├── predictions/   (test_predictions.csv, FP/FN CSVs)
│   └── export/        (model.onnx)
├── efficientnet_b0/
│   └── ...
└── mobilenetv3_large/
    └── ...
```

## Integration with Smart Farm Backend

After training, update `backend/app/mcp/tools/disease_tool.py` to load the trained ONNX model instead of mock logic.
