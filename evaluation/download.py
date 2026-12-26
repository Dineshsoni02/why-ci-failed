"""Downloads the LogChunks data set (Brandt et al., CC BY 4.0) into data/logchunks.

python -m evaluation.download
"""

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://zenodo.org/api/records/3632351/files/LogChunks.zip/content"
MD5 = "aafa45079bdae44e340f4474ca5c4340"
DATA = Path(__file__).resolve().parent.parent / "data" / "logchunks"


def wanted(name: str) -> bool:
    """The logs, the labels and the readme, without the archive's macOS leftovers."""
    return name.startswith("LogChunks/") and name.endswith((".log", ".xml", "readme.md"))


def main() -> int:
    if DATA.exists():
        print(f"Already there: {DATA}")
        return 0
    print("Downloading 24 MB from zenodo.org")
    with urllib.request.urlopen(URL, timeout=120) as response:
        archive = response.read()
    if hashlib.md5(archive).hexdigest() != MD5:
        print("The file is not the one published on Zenodo. Nothing was unpacked.", file=sys.stderr)
        return 1
    # Unpacked next to the target first, so that a cut-off run leaves nothing half done.
    partial = DATA.with_name("logchunks.partial")
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        files.extractall(partial, [name for name in files.namelist() if wanted(name)])
    (partial / "LogChunks").rename(DATA)
    partial.rmdir()
    print(f"Unpacked to {DATA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
