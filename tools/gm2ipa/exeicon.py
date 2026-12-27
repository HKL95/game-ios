"""The icon of a Windows program, read from its resources and returned as the bytes of an .ico file."""
import mmap
import struct

RT_ICON, RT_GROUP_ICON = 3, 14


def _resources(data):
    """Returns (look up a resource type, read a leaf) for a PE file, or None."""
    if data[:2] != b"MZ":
        return None
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        return None
    sections_count, optional_size = struct.unpack_from("<H12xH", data, pe + 6)
    table = pe + 24 + optional_size
    sections = [struct.unpack_from("<4I", data, table + 40 * i + 8) for i in range(sections_count)]

    def offset_of(address):
        for virtual_size, virtual, raw_size, raw in sections:
            if virtual <= address < virtual + max(virtual_size, raw_size):
                return raw + address - virtual
        raise ValueError("address outside the file")

    optional = pe + 24
    directories = optional + (112 if struct.unpack_from("<H", data, optional)[0] == 0x20B else 96)
    address = struct.unpack_from("<I", data, directories + 8 * 2)[0]  # the third directory is resources
    if not address:
        return None
    root = offset_of(address)

    def entries(position):
        named, numbered = struct.unpack_from("<HH", data, position + 12)
        return [struct.unpack_from("<II", data, position + 16 + 8 * i) for i in range(named + numbered)]

    def first_leaf(target):
        while target & 0x80000000:
            target = entries(root + (target & 0x7FFFFFFF))[0][1]
        leaf, size = struct.unpack_from("<II", data, root + target)
        start = offset_of(leaf)
        return data[start:start + size]

    def of_type(kind):
        for ident, target in entries(root):
            if ident == kind and target & 0x80000000:
                return entries(root + (target & 0x7FFFFFFF))
        return []

    return of_type, first_leaf


def _build(data):
    found = _resources(data)
    if not found:
        return None
    of_type, leaf = found
    groups = of_type(RT_GROUP_ICON)
    if not groups:
        return None
    group = leaf(groups[0][1])  # the first group is the one Windows shows for the program
    images = {ident: target for ident, target in of_type(RT_ICON)}
    directory, blobs = [], []
    for i in range(struct.unpack_from("<H", group, 4)[0]):
        width, height, colors, reserved, planes, bits, _, ident = struct.unpack_from("<BBBBHHIH", group, 6 + 14 * i)
        if ident in images:
            blob = leaf(images[ident])
            directory.append((width, height, colors, reserved, planes, bits, len(blob)))
            blobs.append(blob)
    if not blobs:
        return None
    offset = 6 + 16 * len(blobs)
    out = struct.pack("<HHH", 0, 1, len(blobs))
    for fields, blob in zip(directory, blobs):
        out += struct.pack("<BBBBHHII", *fields, offset)
        offset += len(blob)
    return out + b"".join(blobs)


def ico_from_exe(path):
    try:
        with open(path, "rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            return _build(data)
    except (OSError, ValueError, IndexError, struct.error, RecursionError):
        return None
