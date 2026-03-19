# 🗜️ Image Compressor

Python script to compress images with minimal quality loss. Supports JPEG, PNG, and WebP, with an option to define a maximum output file size.

## Installation

```bash
pip install Pillow
```

## Usage

```bash
python compress_image.py <input> [options]
```

### Examples

```bash
# Default compression (85% quality)
python compress_image.py photo.png

# Define output file
python compress_image.py photo.jpg --output photo_smaller.jpg

# Set a maximum file size (useful for upload limits)
python compress_image.py photo.png --target-kb 5900

# Convert to WebP (best compression, recommended for large PNGs)
python compress_image.py photo.png --format webp

# WebP with a size limit
python compress_image.py photo.png --format webp --target-kb 5900

# Manual quality for JPEG/WebP
python compress_image.py photo.jpg --quality 80

# Compress an entire folder
python compress_image.py ./photos/

# Compress recursively
python compress_image.py ./photos/ --recursive
```

## Options

| Flag                | Description                           | Default                   |
| ------------------- | ------------------------------------- | ------------------------- |
| `-o`, `--output`    | Output file path                      | `<name>_compressed.<ext>` |
| `-q`, `--quality`   | Quality for JPEG/WebP (1–100)         | `85`                      |
| `-f`, `--format`    | Convert format: `jpeg`, `png`, `webp` | keeps original            |
| `-r`, `--recursive` | Process subdirectories                | `false`                   |
| `--target-kb`       | Maximum desired output size in KB     | —                         |
| `--keep-metadata`   | Do not strip EXIF metadata            | `false`                   |

## Behavior by Format

### JPEG

- Compression with configurable quality (`--quality`)
- Progressive encoding + optimize enabled
- Strips EXIF metadata by default
- With `--target-kb`: binary search on quality to hit the exact target

### PNG

- **Lossless** format — no real "quality" knob, so gains are limited
- Applies PNG-8 quantization (256 colors) + `compress_level=9`
- With `--target-kb`: tries 4 strategies in sequence until the file fits:
  1. PNG-8, no resize (100%)
  2. PNG-8 + resize to 90%
  3. PNG-8 + resize to 75%
  4. PNG-8 + resize to 60%
- ⚠️ If the target still isn't met, the script recommends converting to WebP

### WebP

- Best quality-to-size ratio (especially for large PNGs)
- `method=6` (maximum compression effort)
- With `--target-kb`: binary search on quality, same as JPEG

## Tips

**Large PNG that needs to stay under an upload limit?**
WebP is the best option — near-identical visual quality at a much smaller file size:

```bash
python compress_image.py image.png --format webp --target-kb 5900
```

**Quality reference for JPEG/WebP:**
| Quality | Result |
|---|---|
| 90–95 | Nearly imperceptible loss, file still large |
| 80–85 | Great balance (default) |
| 70–79 | Good for web, minor loss visible up close |
| < 70 | Visible artifacts, use only when necessary |

## Supported Input Formats

`.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tiff`
