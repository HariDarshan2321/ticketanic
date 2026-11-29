"""Guest photo validation (magic bytes, size), metadata stripping and an in-memory store.

Production would write to a private bucket (random object key, no public ACL) instead of memory.
"""

import secrets
import struct
import threading
from collections import OrderedDict
from dataclasses import dataclass

MAX_BYTES = 5 * 1024 * 1024
MAX_STORED_BYTES = 100 * 1024 * 1024
ALLOWED = ("image/jpeg", "image/png", "image/webp")


class PhotoError(ValueError):
    pass


@dataclass(frozen=True)
class Photo:
    photo_id: str
    content_type: str
    data: bytes


def sniff(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _strip_jpeg(data: bytes) -> bytes:
    out, i = bytearray(b"\xff\xd8"), 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise PhotoError("broken JPEG")
        marker = data[i + 1]
        if marker == 0xDA:  # start of scan: the rest is image data
            return bytes(out + data[i:])
        (length,) = struct.unpack(">H", data[i + 2 : i + 4])
        end = i + 2 + length
        if length < 2 or end > len(data):
            raise PhotoError("broken JPEG")
        segment = data[i:end]
        is_icc = marker == 0xE2 and segment[4:16] == b"ICC_PROFILE\x00"
        # APP1..APP15 carry EXIF/XMP/GPS; COM is free text. Keep JFIF (APP0) and ICC only.
        if not ((0xE1 <= marker <= 0xEF and not is_icc) or marker == 0xFE):
            out += segment
        i = end
    raise PhotoError("broken JPEG")


_PNG_DROP = {b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"}


def _strip_png(data: bytes) -> bytes:
    out, i = bytearray(data[:8]), 8
    while i + 12 <= len(data):
        (length,) = struct.unpack(">I", data[i : i + 4])
        kind = data[i + 4 : i + 8]
        end = i + 12 + length
        if end > len(data):
            raise PhotoError("broken PNG")
        if kind not in _PNG_DROP:
            out += data[i:end]
        i = end
        if kind == b"IEND":
            return bytes(out)
    raise PhotoError("broken PNG")


def _strip_webp(data: bytes) -> bytes:
    chunks, i = bytearray(), 12
    while i + 8 <= len(data):
        kind = data[i : i + 4]
        (size,) = struct.unpack("<I", data[i + 4 : i + 8])
        end = i + 8 + size + (size & 1)
        if i + 8 + size > len(data):
            raise PhotoError("broken WebP")
        chunk = bytearray(data[i:end])
        if kind == b"VP8X" and size >= 1:
            chunk[8] &= ~(0x08 | 0x04) & 0xFF  # clear the EXIF and XMP flags
        if kind not in (b"EXIF", b"XMP "):
            chunks += chunk
        i = end
    if not chunks:
        raise PhotoError("broken WebP")
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WEBP" + bytes(chunks)


_STRIP = {"image/jpeg": _strip_jpeg, "image/png": _strip_png, "image/webp": _strip_webp}


def clean(data: bytes, declared: str | None) -> tuple[str, bytes]:
    """Content type from magic bytes (must match the declared one) and the bytes without EXIF."""
    if len(data) > MAX_BYTES:
        raise PhotoError("photo is larger than 5 MB")
    kind = sniff(data)
    if kind is None or kind != (declared or "").split(";")[0].strip().lower():
        raise PhotoError("only JPEG, PNG or WebP photos")
    return kind, _STRIP[kind](data)


class PhotoStore:
    def __init__(self, max_bytes: int = MAX_STORED_BYTES) -> None:
        self.max_bytes = max_bytes
        self._photos: OrderedDict[str, Photo] = OrderedDict()
        self._size = 0
        self._lock = threading.Lock()

    def put(self, content_type: str, data: bytes) -> Photo:
        photo = Photo(secrets.token_urlsafe(18), content_type, data)
        with self._lock:
            self._photos[photo.photo_id] = photo
            self._size += len(data)
            while self._size > self.max_bytes and len(self._photos) > 1:
                _, old = self._photos.popitem(last=False)
                self._size -= len(old.data)
        return photo

    def get(self, photo_id: str) -> Photo | None:
        with self._lock:
            return self._photos.get(photo_id)

    def clear(self) -> None:
        with self._lock:
            self._photos.clear()
            self._size = 0


photo_store = PhotoStore()
