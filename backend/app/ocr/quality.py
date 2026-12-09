from __future__ import annotations

import cv2
import numpy as np

from .types import IssueCode, PageQuality

# A4 is 210mm wide; these are the pixel widths that correspond to 300 dpi.
A4_WIDTH_MM = 210.0
MIN_USABLE_DPI = 200
TARGET_DPI = 300

# Thresholds are deliberately conservative: it is better to ask for a retake
# than to hand a reviewer a document the engine quietly mangled.
# Calibrated against the synthetic corpus: a sharp 150 dpi scan sits around 40,
# so a threshold of 90 flagged every legitimate scan as blurry.
BLUR_THRESHOLD = 28.0
DARK_THRESHOLD = 60.0
BRIGHT_THRESHOLD = 215.0
CONTRAST_THRESHOLD = 28.0
SKEW_THRESHOLD = 3.0


def estimate_skew(gray: np.ndarray) -> float:
    """Median angle of near-horizontal edges, in degrees. 0 means upright."""
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    min_len = max(40, gray.shape[1] // 5)
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180, threshold=100, minLineLength=min_len, maxLineGap=20
    )
    if lines is None:
        return 0.0

    # OpenCV 4 returns (N, 1, 4) from HoughLinesP and OpenCV 5 returns (N, 4).
    # Flatten to (N, 4) so the unpacking below is true on both.
    segments = np.asarray(lines).reshape(-1, 4)
    angles: list[float] = []
    for x1, y1, x2, y2 in segments[:200]:
        if x2 == x1:
            continue
        angle = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
        if -20.0 < angle < 20.0:
            angles.append(angle)
    return float(np.median(angles)) if angles else 0.0


def estimate_dpi(width_px: int) -> int:
    return int(round(width_px / (A4_WIDTH_MM / 25.4)))


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _ramp(value: float, bad: float, good: float) -> float:
    """0 at `bad`, 1 at `good`, linear in between, robust to either direction."""
    if good == bad:
        return 0.0 if value < good else 1.0
    return _clamp((value - bad) / (good - bad))


def text_contrast(gray: np.ndarray) -> float:
    """Separation between paper and ink, in grey levels.

    A document is mostly white, so the global standard deviation stays low even
    when the text is perfectly legible. Measuring ink against paper instead is
    what actually predicts whether an engine can read the page.
    """
    paper = gray[gray >= 190]
    ink = gray[gray <= 120]
    if paper.size < 50 or ink.size < 20:
        return 0.0
    return float(np.mean(paper) - np.mean(ink))


def assess(gray: np.ndarray, skew: float | None = None) -> PageQuality:
    """Score one page. `skew` lets a caller pass an angle it already measured."""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)

    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = text_contrast(gray)
    if skew is None:
        skew = estimate_skew(gray)
    dpi = estimate_dpi(gray.shape[1])

    issues: list[IssueCode] = []
    if blur < BLUR_THRESHOLD:
        issues.append(IssueCode.BLURRY)
    if brightness < DARK_THRESHOLD:
        issues.append(IssueCode.TOO_DARK)
    elif brightness > BRIGHT_THRESHOLD and contrast < 60:
        # Bright paper is normal; bright paper with no ink separation is glare.
        issues.append(IssueCode.OVEREXPOSED)
    if contrast < CONTRAST_THRESHOLD:
        issues.append(IssueCode.LOW_CONTRAST)
    if dpi < MIN_USABLE_DPI:
        issues.append(IssueCode.LOW_RESOLUTION)
    if abs(skew) > SKEW_THRESHOLD:
        issues.append(IssueCode.SKEWED)

    blur_score = _ramp(blur, BLUR_THRESHOLD * 0.5, BLUR_THRESHOLD * 3.0)
    # Brightness is scored as distance from a comfortable midpoint, not a ramp.
    brightness_score = _clamp(1.0 - abs(brightness - 150.0) / 150.0)
    contrast_score = _ramp(contrast, CONTRAST_THRESHOLD * 0.6, CONTRAST_THRESHOLD * 2.5)
    resolution_score = _ramp(dpi, MIN_USABLE_DPI * 0.6, TARGET_DPI)
    skew_score = _clamp(1.0 - abs(skew) / 10.0)

    score = (
        0.34 * blur_score
        + 0.20 * brightness_score
        + 0.18 * contrast_score
        + 0.18 * resolution_score
        + 0.10 * skew_score
    )

    return PageQuality(
        blur=round(blur, 2),
        brightness=round(brightness, 2),
        contrast=round(contrast, 2),
        skew_deg=round(skew, 2),
        dpi_estimate=dpi,
        score=round(_clamp(score), 4),
        issues=issues,
    )
