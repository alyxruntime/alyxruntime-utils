"""File helpers, in the spirit of ``google.colab.files``.

    from alyxruntime_utils import files

    files.connect("https://my-host:8765/?token=XXXX")   # once per session
    f = files.get_file("model.pt")
    f.download()                                         # saved on this machine
"""

from __future__ import annotations

import inspect
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Optional, Union

from . import protocol

__all__ = [
    "File",
    "FilesError",
    "NoRuntimeError",
    "DownloadError",
    "connect",
    "set_runtime",
    "get_runtime",
    "get_file",
]

ENV_URL = "ALYXRUNTIME_URL"

_DEST_KWARGS = ("dest", "destination", "local_path", "local", "output", "out", "to", "path")

_runtime: Any = None


class FilesError(Exception):
    """Base class for alyxruntime-utils file errors."""


class NoRuntimeError(FilesError):
    """No alyxruntime connection is available."""


class DownloadError(FilesError):
    """A download from the host failed."""


def connect(url: str) -> Any:
    """Connect to a host and use it as the default runtime for this module."""
    from alyxruntime import Runtime

    global _runtime
    _runtime = Runtime.connect(url)
    return _runtime


def set_runtime(runtime: Any) -> None:
    """Use an existing ``alyxruntime.Runtime`` as the default."""
    global _runtime
    _runtime = runtime


def get_runtime() -> Any:
    """Return the default runtime, connecting via $ALYXRUNTIME_URL if set."""
    if _runtime is not None:
        return _runtime
    url = os.environ.get(ENV_URL)
    if url:
        return connect(url)
    raise NoRuntimeError(
        "Not connected. Call files.connect(url), files.set_runtime(rt), "
        f"or set the {ENV_URL} environment variable."
    )


def _in_kernel() -> bool:
    """True when running inside an IPython/Jupyter kernel."""
    try:
        from IPython import get_ipython  # type: ignore
    except ImportError:
        return False
    ip = get_ipython()
    return ip is not None and hasattr(ip, "kernel")


def _emit(bundle: Any) -> None:
    from IPython.display import display  # type: ignore

    display(bundle, raw=True)


def _dest_kwarg(download_fn: Any) -> Optional[str]:
    """Name of the keyword Runtime.download accepts for a local destination."""
    try:
        params = inspect.signature(download_fn).parameters
    except (TypeError, ValueError):
        return None
    for name in _DEST_KWARGS:
        if name in params:
            return name
    return None


class File:
    """A file that lives on the host, addressed by its remote path."""

    def __init__(self, name: str, runtime: Any = None) -> None:
        if not name or not str(name).strip():
            raise ValueError("file name must be a non-empty string")
        self.name = str(name)
        self._runtime = runtime

    def __repr__(self) -> str:
        return f"File({self.name!r})"

    def download(
        self,
        dest: Union[str, "os.PathLike[str]", None] = None,
        overwrite: bool = True,
    ) -> Path:
        """Download this file to the client machine.

        ``dest`` may be a directory (file keeps its name) or a full file path.
        Defaults to the current working directory. Returns the saved path.
        """
        if self._runtime is None and _runtime is None and _in_kernel():
            return self._send_to_client(dest)

        rt = self._runtime if self._runtime is not None else get_runtime()
        basename = Path(self.name).name

        if dest is None:
            target = Path.cwd() / basename
        else:
            target = Path(dest)
            if target.is_dir() or str(dest).endswith(("/", os.sep)):
                target = target / basename
        target = target.expanduser().resolve()

        if target.exists() and not overwrite:
            raise FileExistsError(f"{target} already exists (overwrite=False)")
        target.parent.mkdir(parents=True, exist_ok=True)

        try:
            self._fetch(rt, target, basename)
        except FilesError:
            raise
        except Exception as exc:
            raise DownloadError(f"could not download {self.name!r}: {exc}") from exc
        return target

    def _send_to_client(self, dest: Any) -> Path:
        """Kernel/host mode: push this file to whoever is connected as the client."""
        if dest is not None:
            raise ValueError(
                "dest is chosen by the client when downloading from inside the "
                "runtime; call download() with no arguments"
            )
        src = Path(self.name).expanduser()
        if not src.is_file():
            raise FileNotFoundError(f"{self.name!r} not found on the host")
        for bundle in protocol.iter_bundles(str(src)):
            _emit(bundle)
        return src.resolve()

    def _fetch(self, rt: Any, target: Path, basename: str) -> None:
        kw = _dest_kwarg(rt.download)
        if kw is not None:
            rt.download(self.name, **{kw: str(target)})
            if not target.exists():
                raise DownloadError(f"host reported success but {target} was not created")
            return

        # Runtime.download has no destination argument: it saves into the current
        # directory. Run it from a scratch directory, then move the result.
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                rt.download(self.name)
            finally:
                os.chdir(old_cwd)
            produced = Path(tmp) / basename
            if not produced.exists():
                found = [p for p in Path(tmp).iterdir() if p.is_file()]
                if len(found) != 1:
                    raise DownloadError(f"{self.name!r} was not saved by the runtime")
                produced = found[0]
            shutil.move(str(produced), str(target))


def get_file(name: str, runtime: Any = None) -> File:
    """Return a :class:`File` handle for ``name`` on the host."""
    return File(name, runtime=runtime)
