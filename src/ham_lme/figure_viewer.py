"""Display the exact official figure associated with a question revision."""
from contextlib import closing
from hashlib import sha256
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

class FigureManager:
    """Platform-neutral figure lifecycle; backend owns rendering."""
    def __init__(self, backend):
        self.backend = backend

    def show(self, path, question):
        if not question.figure:
            raise ValueError("No figure for this question")
        images = [(ref.strip(), figure_bytes(path, question.id, ref.strip()))
                  for ref in question.figure.split(",")]
        for ref, data in images:
            self.backend.show(sha256(data).hexdigest(), ref, data)

    def close_all(self):
        self.backend.close_all()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close_all()
