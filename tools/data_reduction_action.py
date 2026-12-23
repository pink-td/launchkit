"""Native cleanup gestures for an isolated, explicitly authored CSV sample."""
from __future__ import annotations
import re
import weakref

OP='data_reduction'
PROBE='deduplicate'
TAG='native-data-action'
KEY='sample:csv-dedup'
HEADERS=('Item','Team','Status')
ROWS=(('Amber','North','Ready'),('Birch','East','Hold'),('Amber','North','Ready'),
      ('Cedar','West','Ready'),('Dune','North','Hold'))
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
STAMPS=weakref.WeakKeyDictionary()

CONTROL_JS=r"""(element)=>{
 if(location.origin!=='https://preview.invalid')return null;
 const visible=e=>{if(!e||e.closest('form,nav,dialog,[role=dialog],a[href],[inert],[hidden],[aria-hidden=true]'))return null;
  const q=e.getBoundingClientRect(),s=getComputedStyle(e);
  const dim=e instanceof HTMLButtonElement&&(e.matches(':disabled')||e.getAttribute('aria-disabled')==='true');
  if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<(dim ? .45 : .98)||q.width<7||q.height<8||
     q.left<0||q.top<0||q.right>1600||q.bottom>1000)return null;
  const hit=document.elementFromPoint(q.x+q.width/2,q.y+q.height/2);
  return hit&&e.contains(hit)?[q.x,q.y,q.width,q.height]:null;
 };
 const norm=s=>String(s||'').trim().replace(/^[\p{Extended_Pictographic}\uFE0F\u200D]+\s+/u,'').replace(/\s+/g,' ');
 const label=e=>norm(e.getAttribute('aria-label')||e.innerText);
 const direct=/^(?:remove|drop) (?:exact )?duplicates?(?: rows| records)?[.!]?$/i;
 const general=/^(?:clean(?: (?:the )?data| csv)?|apply cleaning)[.!]?$/i;
 const settings=direct;
 const purpose=/\b(?:clean csv|csv cleaner|data cleaner|data cleaning|csv cleanup)\b/i;
 const deny=/download|export|upload|publish|delete|remove all|account|password|sign in|token|restore|payment|remote|sync/i;
 const matches=[];
 for(const [i,e] of [...document.querySelectorAll('button')].slice(0,100).entries()){
  if(e.form||['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'].some(k=>e.hasAttribute(k)))continue;
  const s=label(e),ui=norm(e.innerText),box=visible(e);
  if(!box||deny.test(s+' '+ui)||!(direct.test(s)&&direct.test(ui)||general.test(s)&&general.test(ui)))continue;
  if(!direct.test(s)){
    const host=e.closest('main,[role=main]')||document.body;
    if(/^clean[.!]?$/i.test(s)&&!purpose.test(document.title)&&
       ![...host.querySelectorAll('h1,h2')].slice(0,10).some(h=>visible(h)&&purpose.test(label(h))))continue;
    const flags=[...host.querySelectorAll('input[type=checkbox]')].slice(0,80).filter(c=>!c.form&&!c.disabled&&visible(c)&&
      [c.getAttribute('aria-label'),...[...c.labels||[]].map(l=>l.innerText)].some(s=>settings.test(norm(s))));
    if(flags.length!==1||!flags[0].checked)continue;
  }
  const id=e.id&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&
    [...document.querySelectorAll('[id]')].filter(n=>n.id===e.id).length===1?'id:'+e.id:'button:'+i;
  matches.push({index:i,id,box,label:s,enabled:!e.matches(':disabled')&&e.getAttribute('aria-disabled')!=='true',match:e===element,stamp:performance.timeOrigin});
 }
 return matches.length===1?matches[0]:null;
}"""

class Rejected(ValueError):
    pass

def _control(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):return None
    return page.evaluate(CONTROL_JS,None)

def can_prepare(page):
    """Before input, admit only a unique authored cleanup gesture; it may be disabled."""
    return isinstance(_control(page),dict)

def note_import(page,identity):
    from tools.local_samples import dataset
    if not URL.fullmatch(page.url) or identity!=dataset(KEY)['identity']:
        raise Rejected('data_reduction_validated_sample_binding_lost')
    stamp=page.evaluate('performance.timeOrigin')
    STAMPS[page]=(page.url,stamp,identity['sha256'])
    return dict(stamp=stamp,sameDocument=True,control=False,sampleSha256=identity['sha256'],probe='import',fileDelivered=True)

def import_control(page,url,stamp):
    if page.url!=url or page.evaluate('performance.timeOrigin')!=stamp or not URL.fullmatch(url):
        raise Rejected('data_reduction_import_control_left_original_document')
    return dict(stamp=stamp,sameDocument=True,control=True,sampleSha256=expected()['sha256'],
                probe='import',fileDelivered=False)

def expected():
    from tools.local_samples import dataset
    return {'headers':list(HEADERS),'rows':[list(r) for r in ROWS],'sha256':dataset(KEY)['identity']['sha256']}

def _table(page):
    from tools.data_reduction_widgets import observe
    records=observe(page)
    if not isinstance(records,list) or len(records)!=1:return None
    t=records[0]; cols=tuple(q['value'] for q in t['headers'])
    rows=tuple(tuple(q['value'] for q in r['cells']) for r in t['rows'])
    return t if cols==HEADERS and rows==ROWS else None

def candidate_rows(page):
    if page not in STAMPS:return []
    c=_control(page)
    if not isinstance(c,dict) or c.get('enabled') is not True:return []
    url,stamp,sha=STAMPS[page]
    t=_table(page)
    if not t or c['stamp']!=stamp or t['stamp']!=stamp or page.url!=url:return []
    return [dict(c,i=62000,id=c['id'],form=False,tag=TAG,type=TAG,
                 dataReductionKey=t['key'],dataReductionSampleSha256=sha)]

def perform(page,row,probe,*,control):
    if type(control) is not bool or probe!=PROBE:raise Rejected('data_reduction_invalid_operation')
    live=candidate_rows(page)
    if len(live)!=1 or any(row.get(k)!=live[0][k] for k in ('id','dataReductionKey','dataReductionSampleSha256','tag','type')):
        raise Rejected('data_reduction_original_sample_or_control_changed')
    item=live[0]
    if len(row.get('box',[]))!=4 or any(abs(a-b)>3 for a,b in zip(row['box'],item['box'])):
        raise Rejected('data_reduction_original_action_moved')
    handle=page.locator('button').nth(item['index']).element_handle(timeout=960)
    if not handle:raise Rejected('data_reduction_button_is_not_native')
    try:
        c=handle.evaluate(CONTROL_JS)
        if not c or not c.get('match') or c.get('enabled') is not True or any(c[k]!=item[k] for k in ('id','index','stamp','label')):
            raise Rejected('data_reduction_button_identity_changed')
        if control:handle.hover(timeout=1100)
        else:handle.click(timeout=1300)
        if page.url!=STAMPS[page][0] or page.evaluate('performance.timeOrigin')!=STAMPS[page][1]:
            raise Rejected('data_reduction_left_original_document')
    finally:
        handle.dispose()
    return dict(stamp=item['stamp'],sameDocument=True,control=control,
                sampleSha256=item['dataReductionSampleSha256'],probe=PROBE,fileDelivered=False,
                tableKey=item['dataReductionKey'])
