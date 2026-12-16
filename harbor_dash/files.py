"""Bounded file reads under a trusted parent directory."""

import os
import stat
from contextlib import contextmanager


def _check(name):
    if not name or name in (".", "..") or "/" in name or "\x00" in name:
        raise ValueError("Invalid path component")


@contextmanager
def directory(name, parent=None):
    if parent is not None:
        _check(name)
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def read(root, parts, limit):
    """Open each component relative to its parent, including during a live run."""
    if not parts or limit < 0:
        raise ValueError("Path and byte limit required")
    _check(parts[0])
    if len(parts) > 1:
        with directory(parts[0], root) as folder:
            return read(folder, parts[1:], limit)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(parts[0], flags, dir_fd=root), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Not a regular trial output")
        return stream.read(limit + 1)
