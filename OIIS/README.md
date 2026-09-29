# OIIS - Fundamentals of Image and Signal Processing

This directory contains laboratory works for the course "Fundamentals of Image and Signal Processing" (Основы обработки изображений и сигналов).

## Directory Structure

- `1.py` - Implementation of Fast Fourier Transform (FFT) with comparison between a manual recursive implementation and NumPy's `np.fft.fft`, including amplitude/phase tables and spectrum and time-domain signal visualization.

- `2/` - Laboratory work on image filtering using PIL/Pillow:
  - `2.py` - Script applying various filters (blur, contour, sharpen, grayscale, edge enhancement) to images
  - Supporting image files (`1.png`, `2.png`)

- `3/` - Laboratory work on brightness adjustment of images:
  - `3.py` - Script for brightness alignment of one image to a reference image using OpenCV (mean-brightness ratio) and result visualization
  - Reference images (`1.jpg`, `2.jpg`, `3.jpg`, `4.jpg`)

- `4/` - Laboratory work on image segmentation:
  - `4.py` - Script implementing edge-based (Canny) and region-based (Watershed) segmentation methods
  - Source image (`1.png`)

- `5/` - Stereo image processing:
  - Left/right stereo image pairs (`l.jpg`/`r.jpg`, `left.png`/`right.png`, `l1.png`/`l2.png`)
  - `5.py` - Builds a stereo anaglyph from `l.jpg` and `r.jpg`: the red channel is taken from the left image and the green/blue channels from the right one; the result is saved as `anaglyph.jpg`
  - Report in ODT format

- `6/` - Multi-scale template matching on a map (OpenCV):
  - `6.py` - Loads a map image and a template (`rb.png` and `rbt.png` in the script's absolute paths), applies `cv2.equalizeHist` to both and searches for the template with `cv2.matchTemplate` (`TM_CCOEFF_NORMED`) over 17 scales from 0.6 to 1.4, then reports/draws the best match and all matches above a threshold
  - Supporting images (`map.jpg`, `template.jpg`, `rb.png`, `rbt.png`)
  - `1` - Stray file: an unrelated SQL script (database function definitions), not part of the lab
  - Report in ODT format

## Documentation

- `Отчёт ОИИС 1.docx` - Report for laboratory work 1 (in Russian)
- `2/Отчёт ОИИС 2.docx`, `3/Отчёт ОИИС 3.docx` - Reports for laboratory works 2 and 3 (DOCX)
- `4/report.odt`, `5/report.odt`, `6/report.odt` - Reports for laboratory works 4, 5 and 6 (ODT)

## Requirements

Python packages required:
- numpy
- matplotlib
- pillow (PIL)
- opencv-python (cv2)

Beside these packages, the scripts only import Python standard library modules (`cmath`, `math`, `os`). `scipy` is not required — it is never imported.

## Running

From this directory:

```bash
python 1.py
python 2/2.py
python 3/3.py
python 4/4.py
python 5/5.py
python 6/6.py
```

Notes:
- Most scripts open result windows with `matplotlib` (and `5.py` calls `PIL.Image.show()`), so a desktop session with a display is required for full output
- Scripts contain absolute paths from the original development machine (for example `/home/kirillromanoff/...`) for their input images; edit them before running
- Some outputs (`anaglyph.jpg`, `image2_aligned.jpg`, `filtered_*.jpg`) are written to the current working directory

## Notes

All scripts were developed for educational purposes and demonstrate fundamental algorithms in image and signal processing.
File paths in scripts are set to absolute paths referencing the original development environment and may require modification for use in other systems.
