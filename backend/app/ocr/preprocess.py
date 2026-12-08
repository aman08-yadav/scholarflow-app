from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .quality import TARGET_DPI, estimate_skew, estimate_dpi

# Phone photos of a page are usually 1200-4000px wide; below the 300 dpi
# equivalent Tesseract loses fine print, so we upscale rather than downscale.
MAX_UPSCALE = 3.0
MIN_DOC_AREA_RATIO = 0.25


@dataclass
class Preprocessed:
    """Binarised page plus the transform that produced it.

    `matrix` maps original pixel coordinates to preprocessed pixel coordinates.
    Its inverse is what word boxes need in order to line up with the image the
    user is looking at.
    """

    image: np.ndarray
    gray: np.ndarray
    matrix: np.ndarray
    scale: float
    rotation_deg: float
    border_corrected: bool
    original_size: tuple[int, int]

    def to_original(self, x: int, y: int, w: int, h: int) -> tuple[int, int, int, int]:
        inverse = np.linalg.inv(self.matrix)
        corners = np.array(
            [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], dtype=np.float32
        ).reshape(-1, 1, 2)
        mapped = cv2.perspectiveTransform(corners, inverse).reshape(-1, 2)
        x0, y0 = mapped.min(axis=0)
        x1, y1 = mapped.max(axis=0)
        out_w = max(1, int(round(x1 - x0)))
        out_h = max(1, int(round(y1 - y0)))
        return int(round(x0)), int(round(y0)), out_w, out_h


def _order_quad(points: np.ndarray) -> np.ndarray:
    """Order 4 points as top-left, top-right, bottom-right, bottom-left."""
    ordered = np.zeros((4, 2), dtype=np.float32)
    sums = points.sum(axis=1)
    diffs = np.diff(points, axis=1).ravel()
    ordered[0] = points[np.argmin(sums)]
    ordered[2] = points[np.argmax(sums)]
    ordered[1] = points[np.argmin(diffs)]
    ordered[3] = points[np.argmax(diffs)]
    return ordered


def detect_page_quad(image: np.ndarray) -> np.ndarray | None:
    """Largest 4-sided contour that plausibly is the page itself."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 60, 180)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    image_area = float(image.shape[0] * image.shape[1])

    best: np.ndarray | None = None
    best_area = 0.0
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
        area = cv2.contourArea(contour)
        if area < image_area * MIN_DOC_AREA_RATIO:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) == 4 and area > best_area:
            best, best_area = approx.reshape(4, 2).astype(np.float32), area
    return best


def corners_are_paper(image: np.ndarray) -> bool:
    """True when the page already fills the frame.

    A scanned page is white right into all four corners. A phone photo has a
    desk, a hand or a shadow there. Warping a full-page scan to a detected inner
    box (a table rule, a heading underline) shifts every column, so this check
    keeps perspective correction for the photos that actually need it.
    """
    height, width = image.shape[:2]
    pad = max(4, int(min(height, width) * 0.04))
    patches = (image[:pad, :pad], image[:pad, -pad:], image[-pad:, :pad], image[-pad:, -pad:])
    for patch in patches:
        gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY) if patch.ndim == 3 else patch
        if float(np.mean(gray)) < 200.0 or float(np.std(gray)) > 25.0:
            return False
    return True


def _warp_to_page(image: np.ndarray, quad: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    tl, tr, br, bl = _order_quad(quad)
    width = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    height = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if width < 50 or height < 50:
        return image, np.eye(3, dtype=np.float64)
    destination = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl]), destination)
    warped = cv2.warpPerspective(image, matrix, (width, height), flags=cv2.INTER_CUBIC)
    return warped, matrix.astype(np.float64)


def _rotate(image: np.ndarray, degrees: float) -> tuple[np.ndarray, np.ndarray]:
    height, width = image.shape[:2]
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, degrees, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_w = int(height * sin + width * cos)
    new_h = int(height * cos + width * sin)
    matrix[0, 2] += new_w / 2 - center[0]
    matrix[1, 2] += new_h / 2 - center[1]
    rotated = cv2.warpAffine(
        image, matrix, (new_w, new_h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    return rotated, np.vstack([matrix, [0, 0, 1]]).astype(np.float64)


def _resize(image: np.ndarray, scale: float) -> tuple[np.ndarray, np.ndarray]:
    if abs(scale - 1.0) < 1e-3:
        return image, np.eye(3, dtype=np.float64)
    resized = cv2.resize(
        image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
    )
    matrix = np.array([[scale, 0, 0], [0, scale, 0], [0, 0, 1]], dtype=np.float64)
    return resized, matrix


def prepare(image: np.ndarray) -> list[Preprocessed]:
    """Border-correct, deskew and upscale one page, then return read variants.

    Hard binarisation helps a noisy phone photo and can damage clean vector
    text, so both a binarised and a grayscale variant are produced and the
    caller keeps whichever the engine read better.
    """
    original_size = (image.shape[1], image.shape[0])
    working = image
    matrix = np.eye(3, dtype=np.float64)
    border_corrected = False

    quad = detect_page_quad(image) if not corners_are_paper(image) else None
    if quad is not None:
        warped, warp_matrix = _warp_to_page(image, quad)
        if warped is not image:
            working, matrix, border_corrected = warped, warp_matrix, True

    gray = cv2.cvtColor(working, cv2.COLOR_BGR2GRAY) if working.ndim == 3 else working

    rotation = estimate_skew(gray)
    if abs(rotation) > 0.3:
        working, rotate_matrix = _rotate(working, rotation)
        matrix = rotate_matrix @ matrix
        gray = cv2.cvtColor(working, cv2.COLOR_BGR2GRAY) if working.ndim == 3 else working

    dpi = estimate_dpi(gray.shape[1])
    scale = 1.0
    if dpi < TARGET_DPI:
        scale = min(MAX_UPSCALE, TARGET_DPI / max(dpi, 1))
    working, scale_matrix = _resize(working, scale)
    matrix = scale_matrix @ matrix
    gray = cv2.cvtColor(working, cv2.COLOR_BGR2GRAY) if working.ndim == 3 else working

    denoised = cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(denoised)
    binarised = cv2.adaptiveThreshold(
        clahe,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        blockSize=31,
        C=15,
    )

    common = {
        "gray": gray,
        "matrix": matrix,
        "scale": scale,
        "rotation_deg": rotation,
        "border_corrected": border_corrected,
        "original_size": original_size,
    }
    return [
        Preprocessed(image=binarised, **common),
        Preprocessed(image=clahe, **common),
    ]
