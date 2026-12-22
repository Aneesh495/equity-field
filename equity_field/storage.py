"""Bounded, canonical JSON and atomic output replacement."""

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

MAX_FILE = 96_000_000


class Invalid(ValueError):
    """A domain input or an evidence record violated its contract."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def read_bytes(path):
    with Path(path).open("rb") as stream:
        result = stream.read(MAX_FILE + 1)
    require(len(result) <= MAX_FILE, f"file exceeds {MAX_FILE} bytes")
    return result


def _unique(entries):
    result = {}
    for key, value in entries:
        require(key not in result, f"duplicate JSON key {key}")
        result[key] = value
    return result


def read(path):
    return json.loads(read_bytes(path), object_pairs_hook=_unique,
                      parse_constant=_bad_constant, parse_float=_finite_float)


def _finite_float(value):
    number = float(value)
    require(math.isfinite(number), f"nonfinite JSON number {value}")
    return number


def _bad_constant(value):
    raise Invalid(f"invalid JSON constant {value}")


def write_bytes(path, payload):
    require(len(payload) <= MAX_FILE, f"output exceeds {MAX_FILE} bytes")
    dst = Path(path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{dst.name}.", dir=dst.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, dst)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write(path, value):
    write_bytes(path, canonical(value))


def file_digest(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()
