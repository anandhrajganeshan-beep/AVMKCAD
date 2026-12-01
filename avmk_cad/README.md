# AVMK CAD

FMB land survey + Road + Construction desktop app.

## Run
    pip install -r requirements.txt
    python app.py

## Test core calculations (no GUI needed)
    python tests/test_core.py

## Features
- Import points (P,E,N,Z,Code), DXF import/export, project save (.avmk)
- FMB: ladder/chain survey plot, traverse + Bowditch, area in sq.m / cent / acre / hectare, divide plot by area
- Terrain: TIN, contours, grid cut/fill volume
- Road: alignment, station-wise cut/fill with side slopes, end-area volumes, profile, cross-sections, CSV export
- Construction: stake-out table (azimuth, horizontal angle, distance)

## Build .exe
    pip install pyinstaller
    (use build_windows.bat)
