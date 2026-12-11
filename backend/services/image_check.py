"""Uploaded photos must really be photos: an allowed type whose bytes match it.

The browser re-encodes every photo to JPEG before upload (which also drops EXIF/GPS), so anything else
reaching the server is unusual. We check the declared type against the file's magic bytes so a
script, SVG or archive can't be sent to the AI provider dressed up as an image.
"""

import base64
import binascii
import re

ALLOWED = {
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/webp": b"RIFF",
}
PREFIX = re.compile(r"^data:(image/[a-z.+-]+);base64,")
BASE64_BODY = re.compile(r"^[A-Za-z0-9+/]*={0,2}$")
HEAD_CHARS = 64  # enough base64 to read the magic bytes


def is_photo(data_url: str) -> bool:
    match = PREFIX.match(data_url)
    if not match or match.group(1) not in ALLOWED:
        return False
    payload = data_url[match.end():]
    if not payload or not BASE64_BODY.match(payload):
        return False
    try:
        head = base64.b64decode(payload[:HEAD_CHARS], validate=True)
    except (binascii.Error, ValueError):
        return False
    mime = match.group(1)
    if not head.startswith(ALLOWED[mime]):
        return False
    return mime != "image/webp" or head[8:12] == b"WEBP"
