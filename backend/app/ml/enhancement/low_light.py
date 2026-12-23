import cv2
import numpy as np

class LowLightEnhancer:
    """
    Forensic low-light enhancer using Contrast Limited Adaptive Histogram Equalization (CLAHE)
    and gamma adjustment in the LAB color space to preserve color accuracy without blowout.
    """
    def __init__(self, clip_limit: float = 3.0, tile_grid_size: tuple = (8, 8), gamma: float = 1.3):
        self.clip_limit = clip_limit
        self.tile_grid_size = tile_grid_size
        self.gamma = gamma

    def enhance(self, image_bgr: np.ndarray) -> np.ndarray:
        if image_bgr is None or image_bgr.size == 0:
            return image_bgr

        # Convert to LAB color space to equalize only luminance (L channel)
        lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)

        clahe = cv2.createCLAHE(clipLimit=self.clip_limit, tileGridSize=self.tile_grid_size)
        cl = clahe.apply(l)

        # Gamma adjustment for shadow recovery
        inv_gamma = 1.0 / self.gamma
        table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in np.arange(0, 256)]).astype("uint8")
        cl_gamma = cv2.LUT(cl, table)

        merged = cv2.merge((cl_gamma, a, b))
        enhanced_bgr = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
        return enhanced_bgr

low_light_enhancer = LowLightEnhancer()
