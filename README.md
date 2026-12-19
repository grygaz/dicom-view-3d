# DICOM View 3D

A Linux desktop viewer for browsing local DICOM studies and exploring CT scans in three dimensions. Open a folder, select a series and click **MPR / 3D** to see axial, coronal and sagittal slices alongside a rotatable surface. Click a point in any slice to find it in the other two views.

## Download for Linux

**[Download DICOM View 3D for Linux x86_64 from Google Drive (111 MiB)](https://drive.google.com/file/d/1XbhHHl5gagcYeDuxZu4n-t7Qzu2hTWhJ/view)**

Click **Download** in Google Drive. The single executable includes Python and the application libraries. It was tested on Linux Mint 22.3. For 3D rendering, use an X11 or XWayland desktop with OpenGL support.

Open a terminal in the download folder and verify that the SHA-256 checksum matches before running the file.

```bash
echo "811e74f5bc097329495f7f0a93880bf10df74e439f3b2d9527be48577ce003f5  DICOM-View-3D" | sha256sum -c - &&
chmod +x DICOM-View-3D &&
./DICOM-View-3D
```

## Preview

![Linked views of a cardiac CT and a threshold-based 3D surface](screenshots/ct-mpr.png)

## What you can do

- Browse single-frame DICOM images, including compatible CT and MR series. Zoom, pan, invert grayscale and adjust window width and level.
- Explore a compatible axial CT stack with synchronized crosshairs. Switch between Bone, Soft tissue, Lung, Vessels and Spine presets or enter a custom Hounsfield unit (HU) threshold.
- Draw a **3D region** on the axial view to restrict the surface to a rectangular region through the stack. Choose **Full volume** to remove the crop.
- Measure distances in millimeters or angles in degrees within one slice. For angles, select the vertex second.
- Export a four-panel PNG or a binary STL surface in local millimeter coordinates.
- Switch between light and dark themes. English is the default. Choose **Lietuvių kalba** to restart in Lithuanian.

## Screenshots

### Single-slice view
![Cardiac CT in the light theme](screenshots/ct-viewer.png)

### Cropped CT volume
![Dark theme with a cropped thoracic spine region](screenshots/ct-spine.png)

## Run from source on Linux

The tested environment uses Python 3.12, GTK 3 and an X11 or XWayland display with OpenGL. From the project folder on Ubuntu 24.04, install the system packages and create a virtual environment.

```bash
sudo apt install python3-venv python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 libgl1 libxrender1 libxt6
/usr/bin/python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python DICOM
```

With a single mounted DICOM medium under /media, the viewer opens its folder automatically. Otherwise choose a folder, or pass its path as the first argument.

```bash
python DICOM /path/to/study --mpr
python DICOM /path/to/study --lt
```

### Try it without a scan

Generate two synthetic series in a new folder. The generator refuses to overwrite an existing folder.

```bash
python demo.py demo-data
python DICOM demo-data --test
python DICOM demo-data --mpr
```

## Controls

| Gesture | Result |
| --- | --- |
| Scroll over a slice | Browse slices |
| Ctrl + scroll | Zoom |
| Left drag in the series browser | Pan |
| Right drag in the series browser | Change window width and level |
| Right drag in a linked slice | Pan |
| Drag or scroll over the 3D view | Rotate or zoom |
| F11 / Esc in the browser | Toggle / leave full screen |

## Scope and privacy

For education and personal viewing only. The viewer and measurements have not been validated for diagnosis, treatment planning or clinical use.

MPR and surface reconstruction require at least three evenly spaced, axis-aligned monochrome CT slices with matching spatial metadata. MR viewing is limited to compatible 2D files. Multi-frame images are unsupported. Some compressed files need additional pydicom decoders. Unreadable files may be skipped.

HU thresholds can include several tissues and contrast-enhanced vessels at once. They do not identify individual organs. Cropped surfaces may be open at the boundaries of the scan.

The viewer processes files locally. Images may contain burned-in text and series descriptions may contain personal information. Review every screenshot or export before sharing it.
