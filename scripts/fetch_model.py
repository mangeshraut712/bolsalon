"""Install the hash-pinned, upstream Hindi model during image build."""
from hashlib import sha256
from pathlib import Path
from sys import argv
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile
import shutil

def install(url, expected, destination):
    root = Path(destination)
    name = "vosk-model-small-hi-0.22"
    with TemporaryDirectory() as temp:
        archive = Path(temp) / "model.zip"
        with urlopen(url, timeout=90) as source, archive.open("wb") as target:
            shutil.copyfileobj(source, target)
        with archive.open("rb") as stream:
            from hashlib import file_digest
            actual = file_digest(stream, sha256).hexdigest()
        if actual != expected:
            raise SystemExit("Hindi model SHA-256 did not match the pinned archive.")
        with ZipFile(archive) as bundle:
            for entry in bundle.infolist():
                path = Path(entry.filename)
                if path.is_absolute() or ".." in path.parts or path.parts[0] != name:
                    raise SystemExit("Unexpected path in the model archive.")
            bundle.extractall(temp)
        shutil.move(Path(temp) / name, root)

if __name__ == "__main__":
    install(*argv[1:])
