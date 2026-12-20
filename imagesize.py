"""Largura e altura de uma foto (JPEG, PNG ou WebP) sem bibliotecas extra, já com a rotação do telemóvel (EXIF)."""
import struct


def _exif_rotated(seg):
    """True se a foto está rodada 90° (orientação EXIF 5 a 8): largura e altura trocam."""
    if not seg.startswith(b"Exif\x00\x00"):
        return False
    t = seg[6:]
    if len(t) < 8:
        return False
    end = "<" if t[:2] == b"II" else ">"
    try:
        off = struct.unpack(end + "I", t[4:8])[0]
        n = struct.unpack(end + "H", t[off:off + 2])[0]
        for i in range(n):
            e = off + 2 + i * 12
            tag, _typ, _cnt = struct.unpack(end + "HHI", t[e:e + 8])
            if tag == 0x0112:
                return struct.unpack(end + "H", t[e + 8:e + 10])[0] in (5, 6, 7, 8)
    except struct.error:
        return False
    return False


def image_size(path):
    """(largura, altura) ou None."""
    try:
        with open(path, "rb") as f:
            head = f.read(32)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                return struct.unpack(">II", head[16:24])
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                kind = head[12:16]
                data = head + f.read(32)
                if kind == b"VP8 ":
                    w, h = struct.unpack("<HH", data[26:30])
                    return w & 0x3FFF, h & 0x3FFF
                if kind == b"VP8L":
                    b = data[21:25]
                    w = 1 + (((b[1] & 0x3F) << 8) | b[0])
                    h = 1 + (((b[3] & 0x0F) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
                    return w, h
                if kind == b"VP8X":
                    w = 1 + int.from_bytes(data[24:27], "little")
                    h = 1 + int.from_bytes(data[27:30], "little")
                    return w, h
                return None
            if head[:2] == b"\xff\xd8":
                f.seek(2)
                rotated = False
                while True:
                    m = f.read(2)
                    if len(m) < 2 or m[0] != 0xFF:
                        return None
                    marker = m[1]
                    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                        continue
                    seglen = struct.unpack(">H", f.read(2))[0]
                    if marker == 0xE1:
                        rotated = rotated or _exif_rotated(f.read(seglen - 2))
                        continue
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        h, w = struct.unpack(">xHH", f.read(5))
                        return (h, w) if rotated else (w, h)
                    f.seek(seglen - 2, 1)
    except (OSError, struct.error, ValueError):
        return None
    return None
