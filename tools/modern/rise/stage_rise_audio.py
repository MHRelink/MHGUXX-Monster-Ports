import struct
def bank_media(data):
    chunks = {}
    offset = 0
    while offset < len(data):
        kind, size = struct.unpack_from("<4sI", data, offset)
        start = offset + 8
        offset = start + size
        if offset > len(data) or kind in chunks:
            raise ValueError("Invalid Wwise chunk bounds")
        chunks[kind] = data[start:offset]
    return {media: chunks[b"DATA"][start:start + size]
            for media, start, size in struct.iter_unpack("<III", chunks[b"DIDX"])}
