"""Материализация PDF из комплекта документации в рабочую папку."""
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile

from backend.config import CORPUS_DIR, ROOT_DIR


def prepare() -> None:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    for source in sorted((ROOT_DIR / "Documentation" / "Test docs").glob("DOC-*.pdf")):
        target = CORPUS_DIR / source.name
        if target.exists():
            continue
        with NamedTemporaryFile(dir=CORPUS_DIR, delete=False) as handle:
            staged = Path(handle.name)
        try:
            copyfile(source, staged)
            staged.replace(target)
        finally:
            staged.unlink(missing_ok=True)


if __name__ == "__main__":
    prepare()
