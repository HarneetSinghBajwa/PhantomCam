"""One bounded version grammar for release, Windows metadata and the notifier."""
import re

VERSION = re.compile(r"(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})(?:-beta\.([1-9]\d{0,4}))?", re.ASCII)


def version(value):
    match = VERSION.fullmatch(value) if isinstance(value, str) else None
    if not match:
        return None
    a,b,c,n = match.groups()
    result = int(a),int(b),int(c),int(n is None),int(n or 0)
    return result if max(result[:3]) <= 65535 and result[-1] < 65535 else None


def windows(value):
    key = version(value)
    if not key:
        raise ValueError("Invalid release version")
    return (*key[:3], 65535 if key[3] else key[4])
