"""
Camera capture module for image acquisition.
"""

import asyncio
import logging
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


class CameraCapture:
    """Camera interface for capturing images (OpenCV-based)."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
    ) -> None:
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self._cap = None

    def _init_camera(self) -> None:
        """Initialize camera capture."""
        if self._cap is not None:
            return

        try:
            import cv2
            self._cap = cv2.VideoCapture(self.camera_index)
            if self._cap.isOpened():
                self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                logger.info(f"Camera {self.camera_index} initialized ({self.width}x{self.height})")
            else:
                logger.error(f"Failed to open camera {self.camera_index}")
                self._cap = None
        except ImportError:
            logger.error("OpenCV not installed")
            self._cap = None

    async def capture(self) -> Optional[np.ndarray]:
        """Capture a single frame from the camera."""
        self._init_camera()
        if self._cap is None:
            return None

        loop = asyncio.get_event_loop()

        def _read_frame() -> Optional[np.ndarray]:
            import cv2
            ret, frame = self._cap.read()
            if ret and frame is not None:
                return frame
            return None

        try:
            frame = await loop.run_in_executor(None, _read_frame)
            return frame
        except Exception as e:
            logger.error(f"Camera capture error: {e}")
            return None

    async def capture_and_save(self, filepath: str) -> bool:
        """Capture a frame and save to file."""
        frame = await self.capture()
        if frame is None:
            return False

        try:
            import cv2
            cv2.imwrite(filepath, frame)
            logger.info(f"Image saved: {filepath}")
            return True
        except Exception as e:
            logger.error(f"Image save error: {e}")
            return False

    def release(self) -> None:
        """Release the camera."""
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            logger.info("Camera released")
