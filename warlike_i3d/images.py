"""Source image checks from file headers only: format, dimensions and budgets.

Standard library only, so the web workspace and every adapter reject a wrong or
oversized file before any model, Pillow or GPU is involved. Pixel decoding is
still done, and still checked, by the inference worker.
"""
from pathlib import Path
import struct

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 16_000_000
EXTENSIONS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}

def _png(data):
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise ValueError("Truncated PNG header")
    return struct.unpack_from(">II", data, 16)

def _jpeg(data):
    offset = 2
    while offset + 4 <= len(data):
        if data[offset] != 0xFF:
            raise ValueError("Invalid JPEG marker")
        marker = data[offset + 1]
        if marker == 0xFF:  # fill byte before a marker
            offset += 1
            continue
        if marker in (0x01, *range(0xD0, 0xD9)):  # markers without a segment
            offset += 2
            continue
        size = struct.unpack_from(">H", data, offset + 2)[0]
        if size < 2:
            raise ValueError("Invalid JPEG segment")
        # Start-of-frame markers, except DHT (C4), JPG (C8) and DAC (CC).
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if offset + 9 > len(data):
                break
            height, width = struct.unpack_from(">HH", data, offset + 5)
            return width, height
        if marker == 0xDA:  # image data starts: no frame header was found
            break
        offset += 2 + size
    raise ValueError("JPEG frame header not found")

def _webp(data):
    if len(data) < 30:
        raise ValueError("Truncated WEBP header")
    kind = data[12:16]
    if kind == b"VP8X":
        return (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
    if kind == b"VP8L":
        if data[20] != 0x2F:
            raise ValueError("Invalid WEBP lossless header")
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if kind == b"VP8 ":
        if data[23:26] != b"\x9d\x01\x2a":
            raise ValueError("Invalid WEBP lossy header")
        width, height = struct.unpack_from("<HH", data, 26)
        return width & 0x3FFF, height & 0x3FFF
    raise ValueError("Unsupported WEBP variant")

def probe(data):
    """Return (format, width, height) read from the header of PNG, JPEG or WEBP bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        kind, size = "png", _png(data)
    elif data.startswith(b"\xff\xd8"):
        kind, size = "jpeg", _jpeg(data)
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind, size = "webp", _webp(data)
    else:
        raise ValueError("Not a PNG, JPEG or WEBP image")
    return kind, int(size[0]), int(size[1])

def check_image(data, extension):
    """Validate image bytes against their file extension and the size and pixel budgets."""
    expected = EXTENSIONS.get(extension.lower())
    if expected is None:
        raise ValueError("Expected local PNG, JPEG or WEBP")
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Image exceeds 20 MiB")
    kind, width, height = probe(data)
    if kind != expected:
        raise ValueError("Image content does not match its extension")
    if width < 1 or height < 1:
        raise ValueError("Image has no pixels")
    if width * height > MAX_PIXELS:
        raise ValueError("Image exceeds pixel budget")
    return {"format": kind, "width": width, "height": height}

def check_image_file(path):
    """Validate a local image file; the size is checked before the file is read."""
    path = Path(path)
    if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
        raise ValueError("Expected local PNG, JPEG or WEBP")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Image exceeds 20 MiB")
    return check_image(path.read_bytes(), path.suffix)
