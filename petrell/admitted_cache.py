"""Private, disposable storage for successful native grammar admissions."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
from secrets import token_hex
import stat
import sys

from proteus_bootstrap import core
from proteus_bootstrap.modular_parsing import dsl, storage


ENVIRONMENT = "PETRELL_ARTIFACT_CACHE"
FORMAT = "petrell-admitted/1"


def cache_directory():
    """Resolve the Linux cache on each load. An empty override opts out."""
    if not sys.platform.startswith("linux"):
        return None
    override = os.environ.get(ENVIRONMENT)
    if override is not None:
        return Path(override).absolute() if override else None
    base = Path(os.environ.get("XDG_CACHE_HOME", ""))
    if not base.is_absolute():
        home = Path(os.environ.get("HOME", ""))
        if not home.is_absolute():
            return None
        base = home / ".cache"
    return base / "petrell"


def _private(info):
    return info.st_uid == os.geteuid() and not info.st_mode & 0o077


class ArtifactCache:
    def __init__(self, directory):
        self.directory = Path(directory)

    @contextmanager
    def _open(self):
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
        try:
            fd = os.open(self.directory, flags)
        except FileNotFoundError:
            # mkdir(parents=True) applies its mode only to the last component.
            missing = [self.directory]
            for parent in self.directory.parents:
                if parent.exists():
                    break
                missing.append(parent)
            for path in reversed(missing):
                path.mkdir(mode=0o700, exist_ok=True)
            fd = os.open(self.directory, flags)
        try:
            if not _private(os.fstat(fd)):
                raise PermissionError("admitted cache directory must be private")
            yield fd
        finally:
            os.close(fd)

    def read(self, key, root):
        try:
            with self._open() as directory:
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                fd = os.open(key, flags, dir_fd=directory)
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or not _private(info):
                        return None
                    with os.fdopen(fd, "rb", closefd=False) as f:
                        record = f.read()
                finally:
                    os.close(fd)
            stored_key, checksum, payload = record.split(b"\n", 2)
            if (stored_key != key.encode("ascii") or
                    checksum != sha256(payload).hexdigest().encode("ascii")):
                return None
            tree = storage.loads(payload)
            tag, start, rules, dispatch, _ = core.items(tree)
            if (tag == "mg/1" and rules is not None and dispatch is not None
                    and core.tree_equal(start, dsl.word(root))):
                return tree
        except (OSError, ValueError, RecursionError):
            pass
        return None

    def write(self, key, tree):
        payload = storage.dumps(tree).encode("ascii")
        record = key.encode("ascii") + b"\n" + sha256(payload).hexdigest().encode() + b"\n" + payload
        try:
            with self._open() as directory:
                temporary = "." + token_hex(16)
                fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                             0o600, dir_fd=directory)
                try:
                    with os.fdopen(fd, "wb") as f:
                        f.write(record)
                    os.replace(temporary, key, src_dir_fd=directory, dst_dir_fd=directory)
                finally:
                    try:
                        os.unlink(temporary, dir_fd=directory)
                    except FileNotFoundError:
                        pass
        except OSError:
            pass  # An unavailable cache leaves the authoritative in-memory result usable.
