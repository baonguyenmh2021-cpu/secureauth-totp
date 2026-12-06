from pathlib import Path
import os
import tempfile

def export(path: Path, model):
    data = model.model_dump_json(indent=2)
    type(model).model_validate_json(data)
    if len(data.encode("utf-8")) > 1024 * 1024:
        raise ValueError("Artifact too large")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("Symlink not allowed")
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(data)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
