"""Wire format for host -> client file downloads.

The kernel (host) publishes ``display_data`` messages carrying this MIME type.
A file is split into chunks so large files don't create giant messages.
"""

from __future__ import annotations

import base64
import hashlib
import os
import uuid
from typing import Dict, Iterator

MIME = "application/vnd.alyxruntime.download+json"
CHUNK_SIZE = 1024 * 1024  # raw bytes per message
MAX_SIZE = 2 * 1024 ** 3  # refuse anything bigger than 2 GiB


def iter_bundles(path: str, chunk_size: int = CHUNK_SIZE) -> Iterator[Dict[str, object]]:
    """Yield mimebundles (one per chunk) for the file at ``path``."""
    size = os.path.getsize(path)
    if size > MAX_SIZE:
        raise ValueError(f"{path} is {size} bytes; limit is {MAX_SIZE}")

    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
    digest = sha.hexdigest()

    transfer_id = uuid.uuid4().hex
    total = max(1, -(-size // chunk_size))
    name = os.path.basename(path)

    with open(path, "rb") as f:
        for index in range(total):
            data = f.read(chunk_size)
            yield {
                MIME: {
                    "id": transfer_id,
                    "name": name,
                    "size": size,
                    "sha256": digest,
                    "index": index,
                    "total": total,
                    "data": base64.b64encode(data).decode("ascii"),
                },
                "text/plain": (
                    f"[alyxruntime] sending {name} to client "
                    f"({index + 1}/{total}, {size} bytes)"
                ),
            }
