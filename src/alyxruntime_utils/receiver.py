"""Client-side receiver for files sent by ``files.get_file(...).download()``.

Hook it into whatever handles kernel output on the client:

    from alyxruntime_utils.receiver import DownloadReceiver
    receiver = DownloadReceiver()          # saves into ~/Downloads
    ...
    # for every display_data / execute_result message's ``data`` dict:
    saved = receiver.handle(data)          # Path when a file completes, else None
"""

from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
from typing import Any, Dict, Optional, Union

from .protocol import MAX_SIZE, MIME


class ReceiveError(Exception):
    pass


def _safe_name(name: str) -> str:
    # Host-controlled input: keep only the final path component.
    base = os.path.basename(str(name).replace("\\", "/")).strip()
    if base in ("", ".", ".."):
        raise ReceiveError(f"unsafe file name: {name!r}")
    return base


class DownloadReceiver:
    def __init__(self, dest_dir: Union[str, "os.PathLike[str]", None] = None,
                 overwrite: bool = False) -> None:
        # Default: the user's Downloads folder (e.g. C:\\Users\\Robert\\Downloads).
        self.dest_dir = Path(dest_dir) if dest_dir else Path.home() / "Downloads"
        self.overwrite = overwrite
        self._partial: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def is_download(data: Dict[str, Any]) -> bool:
        return isinstance(data, dict) and MIME in data

    def handle(self, data: Dict[str, Any]) -> Optional[Path]:
        """Feed one mimebundle. Returns the saved Path once the file is complete."""
        if not self.is_download(data):
            return None
        msg = data[MIME]
        tid = str(msg["id"])
        size = int(msg["size"])
        total = int(msg["total"])
        index = int(msg["index"])
        if size > MAX_SIZE or total < 1 or not (0 <= index < total):
            raise ReceiveError("invalid download header")

        st = self._partial.get(tid)
        if st is None:
            st = {"name": _safe_name(msg["name"]), "size": size, "sha": msg["sha256"],
                  "total": total, "chunks": {}, "bytes": 0}
            self._partial[tid] = st
        if index not in st["chunks"]:
            raw = base64.b64decode(msg["data"])
            st["bytes"] += len(raw)
            if st["bytes"] > st["size"]:
                del self._partial[tid]
                raise ReceiveError("received more data than announced")
            st["chunks"][index] = raw

        if len(st["chunks"]) < st["total"]:
            return None

        del self._partial[tid]
        blob = b"".join(st["chunks"][i] for i in range(st["total"]))
        if len(blob) != st["size"] or hashlib.sha256(blob).hexdigest() != st["sha"]:
            raise ReceiveError(f"{st['name']}: checksum mismatch, file discarded")

        self.dest_dir.mkdir(parents=True, exist_ok=True)
        target = self.dest_dir / st["name"]
        if target.exists() and not self.overwrite:
            stem, suffix = target.stem, target.suffix
            n = 1
            while target.exists():
                target = self.dest_dir / f"{stem} ({n}){suffix}"
                n += 1
        target.write_bytes(blob)
        return target.resolve()
