"""Bounded candidate snapshots and cooperative local serialization (Linux/POSIX)."""
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile
import warnings

MAX_CANDIDATE_BYTES = 256 * 1024 * 1024


def checked_path(candidate, database=None):
    path=Path(candidate)
    if path.is_symlink() or (database is not None and path.resolve()==Path(database).resolve()):
        raise ValueError("Unsafe candidate path: cannot overwrite database or follow symlink")
    if path.exists():
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
            raise ValueError("Unsafe candidate file")
    return path


def _regular(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.getuid():
        raise ValueError("Unsafe candidate file")


def _signature(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


@dataclass(frozen=True)
class Snapshot:
    path: Path
    data: bytes
    digest: str
    signature: tuple

    def unchanged(self):
        try:
            return _signature(self.path.lstat())==self.signature
        except FileNotFoundError:
            return False


def read(candidate, *, expected=None):
    path=checked_path(candidate)
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as stream:
        before=os.fstat(stream.fileno())
        _regular(before)
        if not 0<before.st_size<=MAX_CANDIDATE_BYTES:
            raise ValueError("Invalid candidate size")
        data=stream.read(MAX_CANDIDATE_BYTES+1)
        after=os.fstat(stream.fileno())
    if not data or len(data)>MAX_CANDIDATE_BYTES:
        raise ValueError("Invalid candidate size")
    digest=sha256(data).hexdigest()
    snapshot=Snapshot(path,data,digest,_signature(before))
    if _signature(after)!=snapshot.signature or not snapshot.unchanged():
        raise ValueError("Candidate changed during read")
    if expected is not None and digest!=expected:
        raise ValueError("Candidate changed since review; review it again")
    return snapshot


@contextmanager
def locked(candidate):
    """Serialize cooperating writers; retain the lock inode across operations.

    A private, trusted parent directory is required. Never unlink the lock
    file while other processes might hold it.
    """
    path=Path(candidate)
    path.parent.mkdir(parents=True,exist_ok=True)
    lock=path.with_name(path.name+".lock")
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NONBLOCK|os.O_NOFOLLOW,0o600)
    try:
        _regular(os.fstat(fd))
        if stat.S_IMODE(os.fstat(fd).st_mode)&0o077:
            raise ValueError("Unsafe candidate lock permissions")
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Candidate is busy; retry after the other operation") from exc
        if not os.path.samestat(os.fstat(fd),lock.lstat()):
            raise ValueError("Candidate lock changed")
        yield
    finally:
        os.close(fd)


def publish(candidate,data):
    """Atomic no-clobber publication; completed temporary file has mode 0600."""
    if not 0<len(data)<=MAX_CANDIDATE_BYTES:
        raise ValueError("Invalid candidate size")
    path=Path(candidate)
    with locked(path):
        checked_path(path)
        with NamedTemporaryFile(dir=path.parent,delete=False) as stream:
            temp=Path(stream.name)
            try:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                os.link(temp,path)
            finally:
                temp.unlink(missing_ok=True)


def require_unchanged(snapshot):
    if not snapshot.unchanged():
        raise ValueError("Candidate changed during operation; review it again")


def remove(snapshot, *, committed=False):
    """Do not remove a detected replacement. Cooperative writers are locked."""
    try:
        require_unchanged(snapshot)
        snapshot.path.unlink()
    except (ValueError,OSError):
        if not committed:
            raise
        warnings.warn("Installation committed; candidate cleanup failed or candidate changed. Review remaining file before removal.",RuntimeWarning)
