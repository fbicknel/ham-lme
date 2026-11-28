"""Display the exact official figure associated with a question revision."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
from .database import connect
from .pool_figures import canonical_figure

def figure_bytes(path, question_id, ref):
    with closing(connect(path)) as db:
        row = db.execute("""SELECT f.image,f.checksum FROM pool_figure f
            JOIN question q ON q.pool_id=f.pool_id
            WHERE q.id=? AND f.figure_id=?""",
            (question_id,canonical_figure(ref))).fetchone()
    if row is None:
        raise ValueError(f"Figure unavailable: {ref}")
    data = row["image"]
    if sha256(data).hexdigest() != row["checksum"]:
        raise ValueError(f"Figure checksum mismatch: {ref}")
    return data

def image_suffix(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a",b"GIF89a")):
        return ".gif"
    raise ValueError("Unsupported figure image format")

def show_figures(path, question, directory, viewer="xdg-open"):
    """Keep extracted files alive for the duration of the examination."""
    if not question.figure:
        raise ValueError("No figure for this question")
    refs = [r.strip() for r in question.figure.split(",")]
    files = []
    for ref in refs:
        data = figure_bytes(path,question.id,ref)
        target = Path(directory)/(sha256(data).hexdigest()+image_suffix(data))
        target.write_bytes(data)
        files.append(target)
    for target in files:
        subprocess.Popen([viewer,str(target)],stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         start_new_session=True)
    return len(files)
