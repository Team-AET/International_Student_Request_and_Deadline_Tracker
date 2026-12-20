"""Local text previews for Word documents. Never follow external links."""
from io import BytesIO
from struct import unpack_from
from xml.etree import ElementTree
from zipfile import ZipFile

import olefile


def word_text(data, extension):
    if extension == ".docx":
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(e.file_size for e in entries) > 32 * 1024**2:
                raise ValueError("Oversized archive")
            if any(e.filename.lower().endswith("vbaproject.bin") for e in entries):
                raise ValueError("Macros are unsupported")
            xml = archive.read("word/document.xml")
            if len(xml) > 8 * 1024**2 or b"<!DOCTYPE" in xml.replace(b"\0", b""):
                raise ValueError("Invalid document XML")
            root = ElementTree.fromstring(xml)
            namespaces = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main",
                          "http://purl.oclc.org/ooxml/wordprocessingml/main")
            if root.tag not in {f"{{{ns}}}document" for ns in namespaces} or root.find("{*}body") is None:
                raise ValueError("Missing Word body")
            return "".join((node.text or "") if node.tag.endswith("}t") else
                           "\n" if node.tag.endswith(("}p", "}br")) else
                           "\t" if node.tag.endswith("}tab") else "" for node in root.iter()).strip()

    # Word 97–2003 stores text in pieces, which can use different encodings.
    with olefile.OleFileIO(BytesIO(data)) as doc:
        if any(part.lower() in ("macros", "vba") for path in doc.listdir() for part in path):
            raise ValueError("Macros are unsupported")
        stream = doc.openstream("WordDocument").read()
        flags = unpack_from("<H", stream, 10)[0]
        if stream[:2] != b"\xec\xa5" or flags & 0x100:
            raise ValueError("Invalid or encrypted Word file")
        table = doc.openstream("1Table" if flags & 0x200 else "0Table").read()
        start, size = unpack_from("<II", stream, 0x1A2)
        clx = table[start:start + size]
        pos = 0
        while clx[pos] == 1:
            pos += 3 + unpack_from("<H", clx, pos + 1)[0]
        length = unpack_from("<I", clx, pos + 1)[0]
        pieces = clx[pos + 5:pos + 5 + length]
        if clx[pos] != 2 or length != len(pieces) or length % 12 != 4:
            raise ValueError("Invalid piece table")
        count = (length - 4) // 12
        end = unpack_from("<I", stream, 76)[0]
        if end > len(stream) or count > 100000:
            raise ValueError("Invalid Word text size")
        parts = []
        previous = 0
        for i in range(count):
            first, last = unpack_from("<II", pieces, i * 4)
            if first != previous or last < first:
                raise ValueError("Invalid character range")
            previous = last
            if first >= end:
                break
            offset = unpack_from("<I", pieces, 4 * (count + 1) + 8 * i + 2)[0]
            compressed = bool(offset & 0x40000000)
            if compressed:
                offset = (offset & 0x3FFFFFFF) // 2
            stop = offset + (min(last, end) - first) * (1 if compressed else 2)
            if stop > len(stream):
                raise ValueError("Invalid text offset")
            parts.append(stream[offset:stop].decode("cp1252" if compressed else "utf-16-le", "replace"))
        return "".join(parts).replace("\r", "\n").replace("\x07", "\t").strip()
