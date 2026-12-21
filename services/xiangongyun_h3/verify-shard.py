#!/usr/bin/env python3
"""Read and verify the first official Ref2VA transformer shard, without a GPU."""

import argparse
import hashlib
import mmap
import os
from pathlib import Path
import stat
import time


SHARD_SIZE = 5_227_812_968
SHARD_SHA256 = "902d6ae787f6d394d0104c1ef3ce19528209715fd5b0292f09d4ef7ca19c8504"
CHUNK_SIZE = 16 * 1024 * 1024


def verify(path: Path, *, size: int = SHARD_SIZE, sha256: str = SHARD_SHA256) -> None:
    # open with O_NOFOLLOW to exercise the ordinary-file layout, not a hub link.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as shard:
        before = os.fstat(shard.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != size:
            raise ValueError(f"expected a regular file of {size} bytes; got {before.st_size} bytes")
        digest = hashlib.sha256()
        with mmap.mmap(shard.fileno(), size, access=mmap.ACCESS_READ) as mapped:
            for offset in range(0, size, CHUNK_SIZE):
                digest.update(mapped[offset:min(offset + CHUNK_SIZE, size)])
        after = os.fstat(shard.fileno())
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise ValueError("file changed during read")
        actual = digest.hexdigest()
        if actual != sha256:
            raise ValueError(f"SHA-256 mismatch: expected {sha256}, got {actual}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shard", type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    try:
        verify(args.shard)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Shard verification failed: {exc}\n")
    elapsed = time.monotonic() - started
    print(f"PASS: {SHARD_SIZE} bytes, SHA-256 {SHARD_SHA256}, {elapsed:.2f} s")


if __name__ == "__main__":
    main()
