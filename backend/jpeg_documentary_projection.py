"""Opaque removal of exactly one Exif header from a pinned documentary JPEG.

This is not a general metadata scrubber. The project screenshot table and
original hash must already have been verified by the caller. Unknown blocks,
orientation changes and embedded or trailing payloads are never admitted.
"""
from __future__ import annotations

CAP=6*1024*1024
EXIF_MAX=48*1024
APP=tuple(bytes((0xFF,n)) for n in range(0xE0,0xF0))


class ProjectionBlocked(ValueError):
    pass


def _need(ok, code):
    if not ok:
        raise ProjectionBlocked(code)


def _upright(tiff):
    _need(len(tiff)>=14 and tiff[:2] in (b"II",b"MM"),"documentary_invalid_exif_envelope")
    order="little" if tiff[:2]==b"II" else "big"
    def word(a,b):
        return int.from_bytes(tiff[a:b],order)
    first=word(4,8)
    _need(word(2,4)==42 and 8<=first<=len(tiff)-6,"documentary_invalid_exif_envelope")
    count=word(first,first+2)
    _need(count<=128 and first+2+count*12+4<=len(tiff),"documentary_invalid_exif_envelope")
    seen=False
    for i in range(count):
        a=first+2+i*12
        # Never dereference values or child structures for any other tag.
        if word(a,a+2)!=0x112:
            continue
        _need(not seen and word(a+2,a+4)==3 and word(a+4,a+8)==1 and word(a+8,a+10)==1,
              "documentary_exif_orientation_not_upright")
        seen=True


def project(raw):
    """Return (bytes to decode, removed_exif); never return metadata values."""
    _need(isinstance(raw,bytes) and 128<=len(raw)<=CAP and
          raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"),
          "documentary_invalid_jpeg_envelope")
    p=2
    segment=None
    frame=False
    jfif=False
    for _ in range(96):
        _need(p+4<len(raw) and raw[p]==0xFF,"documentary_invalid_jpeg_header")
        marker=raw[p+1]
        end=p+2+int.from_bytes(raw[p+2:p+4],"big")
        _need(p+4<=end<=len(raw)-2,"documentary_invalid_jpeg_header")
        head=raw[p+4:end]
        if marker==0xE0:
            _need(not jfif and len(head)==14 and head.startswith(b"JFIF\x00") and head[-2:]==b"\x00\x00",
                  "documentary_unknown_jpeg_attachment")
            jfif=True
        elif marker==0xE1:
            _need(segment is None and len(head)<=EXIF_MAX and head.startswith(b"Exif\x00\x00"),
                  "documentary_unknown_or_repeated_exif")
            _upright(head[6:])
            segment=(p,end)
        elif marker in (0xC0,0xC2):
            _need(not frame,"documentary_multiple_jpeg_frames")
            frame=True
        elif marker==0xDA:
            _need(frame,"documentary_jpeg_frame_missing")
            tail=raw[end:-2]
            _need(not any(m in tail for m in (*APP,b"\xff\xd8",b"\xff\xd9",b"\xff\xfe")),
                  "documentary_late_or_trailing_jpeg_attachment")
            return (raw[:segment[0]]+raw[segment[1]:],True) if segment else (raw,False)
        else:
            _need(marker in (0xDB,0xC4,0xDD),"documentary_unknown_jpeg_attachment")
        p=end
    raise ProjectionBlocked("documentary_jpeg_header_budget")
