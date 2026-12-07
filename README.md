# alyxruntime-utils

Small helpers on top of [alyxruntime](https://pypi.org/project/alyxruntime/).

```
pip install alyxruntime-utils
```

## files

```python
from alyxruntime_utils import files

files.connect("https://my-host:8765/?token=XXXX")  # or set ALYXRUNTIME_URL

file = files.get_file("filename.ext")
file.download()                      # -> saved in the current directory
file.download("data/")               # -> into a folder
file.download("data/renamed.ext")    # -> to an exact path
```

If you already have a `Runtime`, pass it in: `files.set_runtime(rt)` or
`files.get_file("x", runtime=rt)`.

`download()` returns the `pathlib.Path` it saved to and raises
`files.DownloadError` / `files.NoRuntimeError` on problems.

Note: the import name uses an underscore (`alyxruntime_utils`), since hyphens
are not valid in Python module names.

## Downloading from inside the runtime (already connected)

Run this in code executed on the host (e.g. via `alyxruntime run` or `rt.run`):

```python
from alyxruntime_utils import files
files.get_file("results.csv").download()
```

The host sends the file as chunked `display_data` messages (MIME
`application/vnd.alyxruntime.download+json`). The client must pass each
message's `data` dict to a receiver:

```python
from alyxruntime_utils.receiver import DownloadReceiver
receiver = DownloadReceiver()        # saves to your Downloads folder
saved = receiver.handle(data)        # Path when the file is complete
```

This needs a small hook in alyxruntime's client output loop. Files are
checksum-verified, names are stripped to a bare filename, and existing files
are never overwritten.
