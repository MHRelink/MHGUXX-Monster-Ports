"""Read-only GU 1.4 ARC v17 member reader for the monster build scripts."""
from pathlib import Path
import struct
import zlib

HEADER = struct.Struct('<4sHHI')
RECORD = struct.Struct('<64sIIII')


def read_entries(path):
    data = Path(path).read_bytes()
    if len(data) < HEADER.size:
        raise ValueError(f'Truncated GU archive: {path}')
    tag, version, count, _ = HEADER.unpack_from(data)
    end = HEADER.size + count * RECORD.size
    if tag != b'ARC\0' or version != 17 or end > len(data):
        raise ValueError(f'Expected GU ARC v17: {path}')
    rows = []
    for raw, kind, size, packed, pos in RECORD.iter_unpack(memoryview(data)[HEADER.size:end]):
        name = raw.partition(b'\0')[0].decode('utf8')
        parts = name.replace('/', '\\').split('\\')
        if (any(part in ('', '.', '..') or ':' in part for part in parts)
                or pos < end or pos + size > len(data)):
            raise ValueError(f'Invalid GU member {name!r} in {path}')
        rows.append(dict(name=name, hash=kind, offset=pos, csize=size,
                         dsize=packed & 0x3fffffff))
    return data, version, rows


def unpack_one(data, record):
    start = record['offset']
    part = data[start:start + record['csize']]
    expected = record['dsize']
    # Raw members can occur alongside zlib-compressed records in one ARC.
    decoder = zlib.decompressobj()
    try:
        body = decoder.decompress(part, expected + 1)
    except zlib.error:
        if len(part) == expected:
            return part, 'raw'
        raise ValueError(f"Invalid compressed data for {record['name']}") from None
    if decoder.eof and not decoder.unused_data and len(body) == expected:
        return body, 'zlib'
    if len(part) == expected:
        return part, 'raw'
    raise ValueError(f"Incorrect decoded length for {record['name']}")
