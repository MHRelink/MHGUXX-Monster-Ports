"""Read decoded Iceborne ACTP2 action parameters."""
import struct

ACTION = 0x11E2D786  # cActionParamHolder2::ActionData
FORMATS = {0x04B747F9: "f", 0x12491816: "?", 0x23D2FFA3: "I", 0x7422512F: "i",
           0x427A4CE8: "d", 0x20489808: "q", 0x189831BA: "i", 0x1456608C: "16f",
           0x4F9357BC: "4f"}
BOUNDARIES = {0x0EDA89CC, 0x37F2AB36, 0x2D09EBD7, 0x65EA28E0}


class Reader:
    def __init__(self, raw):
        self.raw = raw
        self.at = 0

    def take(self, fmt):
        record = struct.Struct("<" + fmt)
        values = record.unpack_from(self.raw, self.at)
        self.at += record.size
        return values

    def skip(self, count):
        if self.at + count > len(self.raw):
            raise ValueError(f"记录超出文件末尾 @{self.at:#x}")
        self.at += count

    def string(self):
        end = self.raw.find(b"\0", self.at)
        if end < 0:
            raise ValueError(f"字符串缺少结束符 @{self.at:#x}")
        value = self.raw[self.at:end]
        self.at = end + 1
        try:
            return value.decode("utf8")
        except UnicodeDecodeError:
            return value.decode("cp932", "backslashreplace")

    def finish(self):
        if self.at != len(self.raw):
            raise ValueError(f"未解析的尾部 {len(self.raw)-self.at} 字节 @{self.at:#x}")


def property_record(r):
    offset = r.at
    kind, = r.take("I")
    if kind in BOUNDARIES:
        return dict(offset=offset, tag=kind, name="<group/page>", value=None)
    if kind in FORMATS:
        vals = r.take(FORMATS[kind])
        value = vals[0] if len(vals) == 1 else vals
    elif kind == 0x7F9AD296:
        value = r.string()
    elif kind == 0x7576D978:
        value = dict(path=r.string(), dti=r.string())
    elif kind in (0x196D2077, 0x13536B8B):
        magic, major, minor, _, _, count, size = r.take("IHH4I")
        if (magic, major, minor) != (0x534658, 0x13, 0xB):
            raise ValueError(f"未知内嵌对象 @{offset:#x}")
        value = dict(xfs_offset=r.at, xfs_size=size, count=count)
        r.skip(size)
    else:
        raise ValueError(f"未知属性类型 0x{kind:08X} @{offset:#x}")
    name = r.string()
    type_code, = r.take("I")
    type_name = r.string()
    attributes, index, count, user = r.take("IIIB")
    return dict(offset=offset, tag=kind, name=name, type=type_name, type_code=type_code,
                value=value, index=index, count=count, attributes=attributes, user=user)


def actions(raw):
    r = Reader(raw)
    _, signature, version, _, total = r.take("I4sIII")
    if (signature, version) != (b"ap2\0", 2):
        raise ValueError("仅支持 ap2 v2")
    rows = []
    used = 0
    for slot in range(total):
        kind, active, name_id = r.take("IBI")
        if kind != ACTION:
            raise ValueError(f"未知动作类型 {kind:#x}，槽 {slot}")
        if active:
            used += 1
            count, = r.take("I")
            for ordinal in range(count):
                rows.append(dict(slot=slot, ordinal=ordinal, name_id=name_id, **property_record(r)))
    r.finish()
    return dict(format="ap2 v2", slots=total, used=used, properties=len(rows), rows=rows)
