"""Publish a complete extended copy on a local filesystem with one writer."""

import os
import re
import uuid

SELECTOR = ".extended-active"


def active_directory(root):
    """Resolve exactly one generation. Never treat a damaged selector as a legacy copy."""
    selector = root / SELECTOR
    if selector.is_symlink():
        raise ValueError("Invalid extended copy selector.")
    try:
        with selector.open("rb") as stream:
            token = stream.read(33)
    except FileNotFoundError:
        path = root / "extended"
    else:
        if not re.fullmatch(b"[a-f0-9]{32}", token):
            raise ValueError("Invalid extended copy selector.")
        path = root / (".extended-copy-" + token.decode("ascii"))
    if path.is_symlink():
        raise ValueError("Invalid extended copy directory.")
    return path


def publish(root, output):
    """Retain prior files privately. Readers with an open MP4 can finish playback."""
    target = root / "extended"
    selector = root / SELECTOR
    if not os.path.lexists(selector):
        if not os.path.lexists(target):
            output.rename(target)
            return
        prior = root / (".extended-prior-" + uuid.uuid4().hex)
        try:
            target.rename(prior)
        except PermissionError:
            # Windows can deny a directory rename while a player holds its MP4.
            pass
        else:
            try:
                output.rename(target)
            except BaseException:
                prior.rename(target)
                raise
            return

    # Do not move the blocked directory or switch back to it on later repairs.
    # Stage the tiny pointer alongside the already checked files on this volume.
    # Until replace succeeds, no reader can discover the new generation.
    token = uuid.uuid4().hex
    pointer = output.parent / (".extended-next-" + token)
    pointer.write_bytes(token.encode("ascii"))
    output.rename(root / (".extended-copy-" + token))
    os.replace(pointer, selector)
