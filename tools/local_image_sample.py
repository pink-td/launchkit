"""One in-memory synthetic raster and a strictly associated native import."""
from functools import lru_cache
import hashlib
import struct
import zlib

from tools import local_samples as local

KEY = "image:color-study"
WIDTH, HEIGHT = 384, 256
SHA256 = "558ffc3572722975327cbad5c529de4b9e96bbbd804fde19c70a51330565a963"
SELECTOR = "input[type=file],label,button,[role=button]"
TAG = "native-raster-picker"
PALETTE = ((24, 34, 56), (241, 105, 53), (38, 190, 164), (116, 82, 213), (245, 231, 198))
MARKS = (("navy", 31, 20, 12), ("orange", 92, 92, 18), ("teal", 269, 92, 18),
         ("violet", 100, 189, 16), ("paper", 269, 189, 16))


class Rejected(ValueError):
    pass


def _rgb(x, y):
    if 45 <= x <= 144 and 51 <= y <= 132:
        return PALETTE[1]
    if (x - 269)**2 + (y - 92)**2 <= 42**2:
        return PALETTE[2]
    if 70 <= x <= 130 and 165 <= y <= 214:
        return PALETTE[3]
    if (232 <= x <= 307 and 170 <= y <= 208 or 314 <= x <= 321 and 21 <= y <= 48
            or 314 <= x <= 349 and 41 <= y <= 48):
        return PALETTE[4]
    return PALETTE[0]


@lru_cache(1)
def _png():
    raw = b"".join(b"\0" + bytes(c for x in range(WIDTH) for c in _rgb(x, y)) for y in range(HEIGHT))
    blocks = [raw[i:i + 65535] for i in range(0, len(raw), 65535)]
    stored = b"\x78\x01" + b"".join(
        bytes([i == len(blocks) - 1]) + struct.pack("<HH", len(b), 65535 ^ len(b)) + b
        for i, b in enumerate(blocks)) + struct.pack(">I", zlib.adler32(raw))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", stored) + chunk(b"IEND", b"")
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise Rejected("builtin_raster_identity_mismatch")
    return data


def sample(key=KEY):
    if key != KEY:
        raise Rejected("unknown_builtin_raster_sample")
    return {
        "name": "studio-color-study.png", "mimeType": "image/png", "buffer": _png(),
        "sha256": SHA256, "width": WIDTH, "height": HEIGHT,
        "anchors": tuple({"name": name, "x": (x + .5) / WIDTH, "y": (y + .5) / HEIGHT,
                          "rgb": PALETTE[i], "half_size": half}
                         for i, (name, x, y, half) in enumerate(MARKS)),
        "geometry": {"width": WIDTH, "height": HEIGHT,
                     "fiducial": {"rgb": PALETTE[4], "rects": ((314, 21, 322, 49), (314, 41, 350, 49))},
                     "shapeBounds": {"orange": (45, 51, 145, 133), "teal": (227, 50, 312, 135),
                                     "violet": (70, 165, 131, 215), "paper": (232, 170, 308, 209)}},
    }


_FACTS = local.BASE_OBSERVE + r"""
const forbidden=/(?:avatar|profile|payment|billing|checkout|password|account|chat|message|remote|cloud|upload|camera|credential|authentication|sign[\s_-]?in|register|attachment|passport|document|storage|drive|publish|share)/i;
const imageVerb=/^(?:open|import|add|choose|select|load)\s+(?:(?:an?|the|local)\s+)?(?:image|photo|picture)(?:\s+file)?(?:\s+from\s+(?:this|your)\s+(?:device|computer))?[\s…:.]*$/i;
""" + r"""
const shortVerb=/^(open|import|add|choose|select|load)[\s…:.]*$/i;
const triggerLabel=(trigger)=>{
  const label=labels(trigger);
  const visibleText=safeStr(trigger.innerText);
  const word=visibleText.match(shortVerb);
  const title=safeStr(trigger.getAttribute('title'));
  const aria=safeStr(trigger.getAttribute('aria-label'));
  if(word){
    if(!imageVerb.test(title)||title.split(/\s+/,1)[0].toLowerCase()!==word[1].toLowerCase())return '';
    const ariaWord=aria.match(shortVerb);
    if(aria&&aria.toLowerCase()!==title.toLowerCase()&&
       (!ariaWord||ariaWord[1].toLowerCase()!==word[1].toLowerCase()))return '';
    return title;
  }
  return imageVerb.test(label)?label:'';
};
""" + r"""
const contextClean=e=>{
  if(!e||e.ownerDocument!==document||e.getRootNode()!==document||formOwned(e))return false;
  for(let p=e,n=0;p&&n<8;p=p.parentElement,n++){
    const values=[p.id,p.getAttribute('class'),p.getAttribute('name'),p.getAttribute('role'),
                  p.getAttribute('aria-label'),p.getAttribute('title'),p.getAttribute('data-purpose')];
    if(values.some(v=>forbidden.test(String(v||'').slice(0,512))))return false;
  }
  return !forbidden.test(labels(e))&&!forbidden.test(hints(e));
};
const accepts=e=>{
  const value=String(e.getAttribute('accept')||'').trim().toLowerCase();
  if(!value||value.length>120)return false;
  const tokens=value.split(',').map(x=>x.trim());
  return tokens.some(x=>['image/*','image/png','.png'].includes(x))&&
         tokens.every(x=>/^(?:image\/(?:\*|[a-z0-9.+-]+)|\.(?:png|jpe?g|webp|gif|bmp|tiff?|avif|svg|heic|ico))$/.test(x));
};
const explicit=(trigger)=>{
  if(nativeFile(trigger))return trigger;
  if(trigger.localName==='label')return nativeFile(trigger.control)?trigger.control:null;
  const id=String(trigger.getAttribute('aria-controls')||'').trim();
  if(!/^[A-Za-z0-9_.:-]{1,60}$/.test(id))return null;
  const matches=document.querySelectorAll('[id="'+id+'"]');
  return matches.length===1&&nativeFile(matches[0])?matches[0]:null;
};
const fact=(trigger,index)=>{
  if(!visible(trigger)||!contextClean(trigger)||trigger.hasAttribute('href')||trigger.hasAttribute('download'))return null;
  const direct=nativeFile(trigger);
  if(!direct&&!(trigger.localName==='label'||trigger.localName==='button'||trigger.getAttribute('role')==='button'))return null;
  if(trigger.localName==='button'&&trigger.hasAttribute('type')&&trigger.type!=='button')return null;
  const label=direct?(labels(trigger)||'Open image'):triggerLabel(trigger);
  if(!label)return null;
  const file=explicit(trigger);
  if(!fieldClean(file)||!contextClean(file)||file.multiple||!accepts(file))return null;
  // Each associated input must have an unambiguous stable identity. Native
  // labels may link an unnamed field, so identify that one by native DOM order.
  const files=Array.from(document.querySelectorAll('input[type=file]')).slice(0,80);
  const fieldIndex=files.indexOf(file);
  if(fieldIndex<0)return null;
  const id=String(file.id||'');
  if(id&&(!/^[A-Za-z0-9_.:-]{1,60}$/.test(id)||document.querySelectorAll('[id="'+id+'"]').length!==1))return null;
  return {index,fieldIndex,fieldId:id,triggerId:safeStr(trigger.id,60),kind:trigger.localName,
          label,box:box(trigger),direct,stamp:performance.timeOrigin};
};
"""

CANDIDATES_JS = "(nodes)=>{\n" + _FACTS + r"""
if(window!==top||location.origin!=='https://preview.invalid'||nodes.length>180)return [];
return nodes.map((e,i)=>fact(e,i)).filter(Boolean);
}"""

CHOOSER_JS = "(e,trigger)=>{\n" + _FACTS + r"""
if(window!==top||location.origin!=='https://preview.invalid'||explicit(trigger)!==e)return null;
return fact(trigger,-1);
}"""

LIVE_JS = "(e)=>{\n" + _FACTS + r"""
if(window!==top||location.origin!=='https://preview.invalid')return null;
return fact(e,Array.from(document.querySelectorAll('input[type=file],label,button,[role=button]')).indexOf(e));
}"""


def _url(page):
    try:
        return local._offline_page(page)
    except local.Rejected:
        raise Rejected("only_isolated_offline_preview_origin") from None


def candidate_rows(page):
    _url(page)
    facts = page.locator(SELECTOR).evaluate_all(CANDIDATES_JS)
    if not isinstance(facts, list) or not facts or len(facts) > 180:
        return []
    fields = {f["fieldIndex"] for f in facts}
    if len(fields) != 1:
        return []
    direct = [f for f in facts if f["direct"]]
    # Prefer an explicitly labelled purpose; collapse a single native
    # input alongside its one explicit trigger, but don't guess among triggers.
    triggers = [f for f in facts if not f["direct"]]
    if len(triggers) > 1 or len(direct) > 1:
        return []
    f = (triggers or direct)[0]
    idx = f["index"]
    key = f'{f["fieldIndex"]}:{f["fieldId"]}:{f["kind"]}:{f["triggerId"]}'
    return [{"i": 50000 + idx, "id": key, "pickerKey": key, "pickerIndex": idx,
             "imagePicker": True, "tag": TAG, "type": TAG, "label": f["label"],
             "box": f["box"], "sampleKeys": [KEY], "fact": f}]


def _target(page, row, key):
    if key != KEY or not isinstance(row, dict) or row.get("imagePicker") is not True:
        raise Rejected("not_a_verified_raster_picker")
    rows = candidate_rows(page)
    if len(rows) != 1 or any(rows[0][k] != row.get(k)
                             for k in ("pickerKey", "pickerIndex", "label", "box", "fact")):
        raise Rejected("raster_picker_changed_or_ambiguous")
    handle = page.locator(SELECTOR).nth(rows[0]["pickerIndex"]).element_handle(timeout=1200)
    if handle is None or handle.evaluate(LIVE_JS) != rows[0]["fact"]:
        raise Rejected("visible_picker_became_unavailable")
    return handle, rows[0]["fact"]


def hover_sample(page, row, key=KEY):
    start = _url(page)
    handle, _ = _target(page, row, key)
    handle.hover(timeout=1200)
    if _url(page) != start:
        raise Rejected("offline_page_navigated_during_raster_hover")


def apply_sample(page, row, key=KEY):
    from playwright.sync_api import TimeoutError
    start = _url(page)
    handle, saved = _target(page, row, key)
    try:
        with page.expect_file_chooser(timeout=1320) as event:
            handle.click(timeout=1200)
        chooser = event.value
    except TimeoutError:
        raise Rejected("visible_trigger_did_not_open_a_native_filechooser") from None
    if chooser.page != page or _url(page) != start:
        raise Rejected("filechooser_not_on_same_isolated_page")
    actual = chooser.element.evaluate(CHOOSER_JS, handle)
    if not isinstance(actual, dict) or any(actual.get(k) != saved[k] for k in
                                           ("fieldIndex", "fieldId", "triggerId", "kind", "label", "box", "direct", "stamp")):
        raise Rejected("filechooser_did_not_match_explicit_raster_association")
    data = sample(key)
    chooser.set_files({k: data[k] for k in ("name", "mimeType", "buffer")}, timeout=1600)
    if _url(page) != start:
        raise Rejected("offline_page_navigated_during_raster_import")
    return {"sample": key, "sha256": SHA256, "delivery": "trusted-native-filechooser", "proof": False}
