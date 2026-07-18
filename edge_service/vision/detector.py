"""
YOLOv8 disease detection for lettuce using ONNX Runtime.
"""

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

logger = logging.getLogger(__name__)


class DiseaseDetector:
    """YOLOv8-based lettuce disease detection using ONNX Runtime."""

    # Disease class labels for lettuce
    CLASS_NAMES = [
        "healthy",
        "downy_mildew",
        "powdery_mildew",
        "bacterial_leaf_spot",
        "tip_burn",
        "aphid_damage",
        "slug_damage",
        "nutrient_deficiency",
    ]

    def __init__(
        self,
        model_path: str = "models/yolov8n_lettuce.onnx",
        confidence: float = 0.5,
        iou_threshold: float = 0.45,
    ) -> None:
        self.model_path = model_path
        self.confidence = confidence
        self.iou_threshold = iou_threshold
        self._session = None
        self._input_name = None
        self._output_name = None

    def _load_model(self) -> None:
        """Lazy-load the ONNX model."""
        if self._session is not None:
            return

        try:
            import onnxruntime as ort

            model_file = Path(self.model_path)
            if not model_file.exists():
                logger.error(f"ONNX model not found at {self.model_path}")
                return

            # Use CPUExecutionProvider for Raspberry Pi compatibility
            self._session = ort.InferenceSession(
                str(model_file), providers=["CPUExecutionProvider"]
            )
            self._input_name = self._session.get_inputs()[0].name
            self._output_name = self._session.get_outputs()[0].name
            logger.info(f"ONNX model loaded: {self.model_path}")
        except ImportError:
            logger.error("onnxruntime not installed")
        except Exception as e:
            logger.error(f"Failed to load ONNX model: {e}")

    def _preprocess(self, image: np.ndarray) -> np.ndarray:
        """Preprocess OpenCV BGR image for YOLOv8 ONNX."""
        import cv2

        # Resize to 640x640 (standard YOLOv8 input)
        img = cv2.resize(image, (640, 640))
        # Convert BGR to RGB
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        # Normalize to [0, 1]
        img = img.astype(np.float32) / 255.0
        # Transpose from HWC to CHW
        img = img.transpose((2, 0, 1))
        # Add batch dimension (BCHW)
        img = np.expand_dims(img, axis=0)
        return img

    def _postprocess(
        self, output: np.ndarray, orig_shape: tuple
    ) -> List[Dict[str, Any]]:
        """Postprocess YOLOv8 ONNX output."""
        # output shape: (1, 84, 8400) -> 84 = 4 bbox coords + 80 class scores
        # We need to transpose to (8400, 84)
        predictions = output[0].T

        boxes = []
        scores = []
        class_ids = []

        orig_h, orig_w = orig_shape[:2]
        x_factor = orig_w / 640.0
        y_factor = orig_h / 640.0

        for row in predictions:
            class_scores = row[4:]
            class_id = int(np.argmax(class_scores))
            score = float(class_scores[class_id])

            if score > self.confidence:
                x, y, w, h = row[0], row[1], row[2], row[3]
                
                # Convert to top-left and bottom-right
                left = int((x - w / 2) * x_factor)
                top = int((y - h / 2) * y_factor)
                right = int((x + w / 2) * x_factor)
                bottom = int((y + h / 2) * y_factor)

                boxes.append([left, top, right - left, bottom - top]) # format for cv2.dnn.NMSBoxes: [x, y, w, h]
                scores.append(score)
                class_ids.append(class_id)

        detections = []
        if not boxes:
            return detections

        import cv2
        # Apply Non-Maximum Suppression
        indices = cv2.dnn.NMSBoxes(boxes, scores, self.confidence, self.iou_threshold)

        for i in indices:
            # OpenCV 4.x NMSBoxes returns a list/tuple of scalar indices, earlier versions might wrap it
            idx = i if isinstance(i, (int, np.integer)) else i[0]
            box = boxes[idx]
            cls_id = class_ids[idx]
            
            class_name = (
                self.CLASS_NAMES[cls_id]
                if cls_id < len(self.CLASS_NAMES)
                else f"class_{cls_id}"
            )
            
            detections.append({
                "class": class_name,
                "class_id": cls_id,
                "confidence": round(scores[idx], 3),
                "bbox": {
                    "x1": max(0, box[0]),
                    "y1": max(0, box[1]),
                    "x2": min(orig_w, box[0] + box[2]),
                    "y2": min(orig_h, box[1] + box[3]),
                },
            })

        return detections

    def _detect_sync(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """Synchronous detection method."""
        if self._session is None:
            return []

        input_tensor = self._preprocess(image)
        outputs = self._session.run(
            [self._output_name], {self._input_name: input_tensor}
        )
        return self._postprocess(outputs[0], image.shape)

    async def detect(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """
        Run disease detection on an image asynchronously.

        Args:
            image: BGR numpy array from camera.

        Returns:
            List of detection results with class, confidence, and bbox.
        """
        self._load_model()
        
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, self._detect_sync, image)
        
        if results:
            logger.info(f"Detected {len(results)} findings")
            
        return results
