# ADR-0009: Locate markups by image registration and calibration, not AI-estimated coordinates

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

To place a new wall or move an element, the markup app must turn a point on the architect's screenshot into model millimetres. The screenshot is usually cropped, scaled or slightly rotated compared with the clean export the app takes from Revit. In testing, Gemini claimed a cropped and rescaled screenshot "matches exactly", which put a wall in the wrong place.

## Options considered

1. **Ask the AI for model coordinates directly.** Simplest, but unreliable; the AI has no metric sense of the drawing.
2. **Ask the person to click reference points.** Accurate, but tedious on every review.
3. **Compute the geometry:**
   - Align the screenshot to the clean export with OpenCV feature matching: SIFT, then a RANSAC similarity transform.
   - Calibrate the export to model coordinates by fitting an affine transform to room labels. The AI finds the labels on the image, and Revit supplies their known positions. Outliers are rejected.

## Decision

Option 3. The AI only says *where on the screenshot* a markup is. Fixed geometry converts that into model coordinates, using the registration matrix and then the calibration matrix. Results within 3° of a model axis are snapped square. Registration and calibration quality (inliers, RMS error) are shown to the reviewer. Without a calibrated plan view, geometry-creating changes are blocked.

## Consequences

- **Good:**
  - Positions are as accurate as the drawing allows. Test case: 1764 inliers, calibration error 4/1000 of the image.
  - The AI can't invent coordinates.
- **Bad / costs:**
  - Placing geometry needs a **plan view with room labels**. Sections, elevations and 3D views support only edits to existing elements.
  - Heavily redrawn markups, such as a hand sketch rather than an annotated screenshot, may not register. The app then falls back to identity and says so.

## Links

`markup_app/vision.py` (`register`, `fit_calibration`, `Geo`, `snap_segment`), ADR-0008
