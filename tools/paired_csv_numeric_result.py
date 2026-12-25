"""Read-only native numeric R1/R2 witnesses for the paired-CSV verifier."""
from __future__ import annotations

from decimal import Decimal
import re

KIND = 'native-paired-csv-numeric-delta'
KEY_CHANGED = 'Lattice 31'
KEY_STABLE = 'Stable 72'
FIELD = 'Value'
_NUMBER = re.compile(r'[+-]?[0-9]{1,12}(?:\.[0-9]{1,6})?', re.ASCII)
_HEADER = re.compile(r'(?i)([^()]+?)\s*\(\s*([^()]+?)\s*\)')
_KEY = frozenset(('key','row key','record','id','identifier'))
_BEFORE = frozenset(('a','file a','original','reference','before'))
_AFTER = frozenset(('b','file b','comparison','new','after'))
_DELTA = frozenset(('diff','difference','delta','change','b - a','after - before','new - original'))
_CHANGED = frozenset(('difference','different','changed','mismatch'))
_STABLE = frozenset(('match','same','equal','unchanged'))


_SCRIPT = r"""() => {
 if(window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash)return [];
 const shown = el => {
   if (!el || !el.isConnected || !el.getClientRects().length) return false;
   for(let p=el; p; p=p.parentElement){
     const s=getComputedStyle(p);
     if(p.hidden || p.getAttribute('aria-hidden')==='true' || s.display==='none' ||
        s.visibility!=='visible' || Number(s.opacity)<0.9 || s.contentVisibility==='hidden') return false;
   }
   return true;
 };
 const box = r => [r.x,r.y,r.width,r.height].map(v=>Math.round(v*10)/10);
 const good = r => r.width>1 && r.height>1 &&
   [r.x,r.y,r.width,r.height].every(v=>Number.isFinite(v)&&Math.abs(v)<100000);
 const cell = el => {
   if(!shown(el) || el.colSpan!==1 || el.rowSpan!==1 || el.querySelector('table,input,textarea,select,button,svg,canvas,[contenteditable="true"]')) return null;
   const raw=el.innerText.trim().replace(/\s+/g,' ');
   if(!raw || raw.length>120) return null;
   const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
   let node, words=[], rects=[], elRect=el.getBoundingClientRect();
   while(node=walker.nextNode()){
     const match=String(node.nodeValue).match(/\S(?:[\s\S]*\S)?/);
     if(!match || !shown(node.parentElement)) continue;
     const range=document.createRange();
     range.setStart(node,match.index);
     range.setEnd(node,match.index+match[0].length);
     for(const r of range.getClientRects()){
       if(!good(r) || r.x<elRect.left-1 || r.y<elRect.top-1 ||
          r.right>elRect.right+1 || r.bottom>elRect.bottom+1) return null;
       rects.push(box(r));
     }
     words.push(match[0]);
     if(rects.length>8) return null;
   }
   if(!rects.length || words.join(' ').replace(/\s+/g,' ').trim()!==raw) return null;
   return {text:raw, boxes:rects, box:box(elRect)};
 };
 const tables=Array.from(document.querySelectorAll('table'));
 if(tables.length>30) return [];
 const out=[];
 for(const [tableIndex,t] of tables.entries()){
   if(t.parentElement.closest('table') || !shown(t) || !t.tHead ||
      t.tHead.rows.length!==1 || t.rows.length>200) continue;
   const head=t.tHead.rows[0];
   if(head.cells.length<4 || head.cells.length>24 ||
      Array.from(head.cells).some(c=>c.tagName!=='TH' ||
        (c.scope && c.scope!=='col'))) continue;
   const headers=Array.from(head.cells,cell);
   const rect=t.getBoundingClientRect();
   if(!good(rect)) continue;
   const rows=[];
   for(const body of t.tBodies){
     for(const r of body.rows){
       if(shown(r) && r.cells.length===headers.length &&
          Array.from(r.cells).some(c=>/^(Lattice 31|Stable 72)$/.test(c.innerText.trim())))
         rows.push({index:r.rowIndex,cells:Array.from(r.cells,cell),box:box(r.getBoundingClientRect())});
     }
   }
   out.push({index:tableIndex, box:box(rect), headers, rows});
 }
 return out;
}"""


def _normalized(text):
    return ' '.join(text.casefold().split())


def _number(text):
    if isinstance(text,str) and _NUMBER.fullmatch(text):
        return Decimal(text)
    return None


def _roles(headers,field):
    roles={}
    expected=_normalized(field)
    for i,cell in enumerate(headers):
        if cell is None:
            continue
        label=_normalized(cell['text'])
        role=None
        if label in _KEY:
            role='key'
        elif label=='status':
            role='status'
        else:
            m=_HEADER.fullmatch(label)
            if m and _normalized(m[1])==expected:
                tail=_normalized(m[2])
                if tail in _BEFORE: role='before'
                elif tail in _AFTER: role='after'
                elif tail in _DELTA: role='delta'
        if role:
            if role in roles:
                return None
            roles[role]=i
    return roles if {'key','before','after','delta'}.issubset(roles) else None


def _union(boxes):
    x=min(b[0] for b in boxes)
    y=min(b[1] for b in boxes)
    return [x,y,max(b[0]+b[2] for b in boxes)-x,max(b[1]+b[3] for b in boxes)-y]


def _line(table, roles, key, expected, status):
    def hit(row):
        id_cell=row['cells'][roles['key']]
        return id_cell is not None and id_cell['text']==key
    matches=[row for row in table['rows'] if hit(row)]
    if len(matches)!=1:
        return None
    row=matches[0]
    cells={r:row['cells'][i] for r,i in roles.items()}
    if any(c is None for c in cells.values()):
        return None
    found=tuple(_number(cells[role]['text']) for role in ('before','after','delta'))
    if found!=expected or found[1]-found[0]!=found[2]:
        return None
    if 'status' in cells and _normalized(cells['status']['text']) not in status:
        return None
    return {'key':key,'rowIndex':row['index'],'box':row['box'],'cells':cells}


def observe(page, *, field=FIELD):
    """Return one unambiguous table and two native rows; no clicks or scrolling.

    Boxes are CSS pixels relative to the viewport; a valid row can be below it.
    The caller must bind the A/B meanings to its controlled File A/File B
    inputs, and must re-observe after any scrolling before claiming pixels.
    """
    if not isinstance(field,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9 ]{0,39}',field):
        return None
    choices=[]
    for table in page.evaluate(_SCRIPT):
        roles=_roles(table['headers'],field)
        if roles is None:
            continue
        changed=_line(table,roles,KEY_CHANGED,(18,47,29),_CHANGED)
        stable=_line(table,roles,KEY_STABLE,(12,12,0),_STABLE)
        if changed and stable:
            heads={r:table['headers'][i] for r,i in roles.items()}
            witnesses=[b for line in (changed,stable) for cell in line['cells'].values() for b in cell['boxes']]
            witnesses.extend(b for cell in heads.values() for b in cell['boxes'])
            choices.append({'kind':KIND,'field':field,'tableIndex':table['index'],
                            'tableBox':table['box'],'changed':changed,'stable':stable,
                            'headers':heads,'resultROI':_union(witnesses),'witnessBoxes':witnesses})
    return choices[0] if len(choices)==1 else None
