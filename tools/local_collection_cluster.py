"""Read-only facts for a tiny local collection editor without a native form.

Only a sandbox controller may act on returned candidates. These facts never
prove a result, submit a value, navigate, or create a locator.
"""
from __future__ import annotations

import math
import re
import unicodedata

SAMPLES = (('DEMO-042','Amber notebook'),('DEMO-087','Cedar sketchpad'))
ORIGIN = 'https://preview.invalid'

COLLECTION_FACTS_JS = r"""
(nodes)=>{
 if(location.origin!=='https://preview.invalid')return [];
 const all=Array.from(nodes||[]);if(all.length>140)return [];
 const ix=new Map(all.map((n,i)=>[n,i]));
 const samples=__CLUSTER_SAMPLES__;
 const word=s=>typeof s==='string'?s.normalize('NFKD').replace(/\p{M}/gu,'').trim().replace(/\s+/g,' ').toLowerCase():'';
 const collect=/\b(?:inventory|inventarios?|inventaris|persediaan|stok|stock|items?|articles?|articulos?|records?|library|libraries|biblioteca|perpustakaan|collection|coleccion|colecoes|koleksi|catalogue|catalogo|katalog|products?|productos?|barang|existencias)\b|库存|庫存|存货|存貨|物品|商品|条目|條目|藏品|馆藏|館藏|目录|目錄|物料|图书馆|圖書館/;
 const code=/^(?:sku|code|(?:item|product|stock|record)\s+(?:code|id|number|sku)|kode(?:\s+(?:barang|produk|item))?|codigo(?:\s+(?:(?:de(?:l)?|del)\s+)?(?:articulo|producto|item|registro))?)$|^(?:(?:商品|物品|条目|條目|产品|產品|物料)(?:代码|代碼|编码|編碼|编号|編號)|代码|代碼|编码|編碼|编号|編號|货号|貨號)$/;
 const item=/^(?:name|title|(?:item|product|stock|record)\s+(?:name|title)|nama(?:\s+(?:barang|produk|item))?|nombre(?:\s+(?:(?:de(?:l)?|del)\s+)?(?:articulo|producto|item|registro))?)$|^(?:(?:商品|物品|条目|條目|产品|產品|物料)(?:名|名称|名稱)|名称|名稱)$/;
 const add=/^(?:add(?:\s+(?:(?:an?|the|new)\s+)?(?:item|product|record|entry|stock))?|tambah(?:kan)?(?:\s+(?:barang|produk|item|entri))?|(?:anadir|agregar)(?:\s+(?:(?:un|el|nuevo)\s+)?(?:articulo|producto|registro|item))?)$|^(?:添加|新增|加入)(?:物品|商品|条目|條目|产品|產品|记录|記錄|库存|庫存)?$/;
 const addToList=/^(?:add to (?:the )?list|tambah(?:kan)? ke daftar|(?:agregar|anadir) a la lista|添加到清[单單]|加入清[单單]|新增到清[单單])$/;
 const risky=/\b(?:password|passcode|pin|otp|verification|verify|confirm\s+email|login|log\s+in|sign[\s-]?(?:in|up)|sso|oauth|auth|admin|profile|account|email|e-mail|phone|tel|mobile|sms|address|postal|zip.code|credit|cardholder|cvv|iban|payment|pay|bank|order|billing|checkout|invoice|purchase|buy|upload|attach|import|export|send|sync|share|publish|invite|connect|remote|delete|remove|reset|clear|erase|destroy|logout|contrasena|correo|telefono|cuenta|pago|pagar|comprar|enviar|subir|publicar|eliminar|borrar|sandi|akun|surel|telepon|bayar|beli|kirim|unggah|hapus)\b|地址|登录|登入|注册|註冊|账号|帳號|账户|帳戶|邮箱|郵箱|手机|手機|电话|電話|密码|密碼|短信|确认码|驗證|验证|付款|支付|购买|購買|订单|訂單|分享|发送|發送|上传|上傳|附件|发布|發布|删除|刪除|清空|移除|重置|远程|遠程|https?:\/\//;
 const qc='input,button,select,textarea,a[href],iframe,object,embed,[contenteditable],[role=button]';
 const guards=['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','download'];
 function txt(v){return typeof v==='string'?v.trim().replace(/\s+/g,' ').slice(0,90):''}
 function label(e){
   return [e.getAttribute('aria-label'),e.labels?.[0]?.innerText,e.innerText,e.getAttribute('title'),
           e.getAttribute('placeholder'),e.tagName==='INPUT'&&e.type==='button'?e.value:'']
          .find(x=>typeof x==='string'&&x.trim())||'';
 }
 function normLabel(e){return word(label(e)).replace(/[:：*＊]\s*$/,'');}
 function codeLabel(e){
   const raw=label(e);
   if(typeof raw!=='string'||raw.length>125)return '';
   const s=raw.trim().replace(/\s+/g,' ');
   const m=s.match(/^(.{1,85}?)\s*([（(])\s*(?:e\.?\s*g\.?|example|contoh|misal|ej(?:emplo)?\.?|示例|例如)\s*[:：]?\s*([a-z]{1,8}[-_]?[0-9]{1,7})\s*([）)])$/iu);
   // Do not alter the original label used for risk checks or live identity.
   return m&&((m[2]==='(')===(m[4]===')'))&&/^[\x21-\x7e]+$/.test(m[3])?
       word(m[1]).replace(/[:：*＊]\s*$/,''):normLabel(e);
 }
 function metadata(e){return word([label(e),e.id,e.name,e.autocomplete,e.getAttribute('placeholder'),
                                   e.getAttribute('aria-label'),e.getAttribute('title')].filter(Boolean)
                       .join(' ').replace(/([a-z0-9])([A-Z])/g,(_,a,b)=>a+' '+b).replace(/_/g,' '));}
 function bounds(e,inert=false){
   if(!e||e.closest('[hidden],[inert],[aria-hidden="true"]'))return null;
   const b=e.getBoundingClientRect(),s=getComputedStyle(e);
   if(!Number.isFinite(b.x)||!Number.isFinite(b.y)||s.visibility!=='visible'||s.display==='none'||
      Number(s.opacity)<(inert?.23:.75)||b.width<10||b.height<10||b.x<0||b.y<0||
      b.right>innerWidth||b.bottom>innerHeight)return null;
   const h=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
   if(!h||!(e.contains(h)||(inert&&h!==document.body&&h.contains(e))))return null;
   return [b.x,b.y,b.width,b.height];
 }
 function highRisk(e){
   return e.form||e.closest('form,dialog[aria-label*="account" i]')||
     guards.some(k=>e.hasAttribute(k))||risky.test(metadata(e))||
     /^(?:email|password|tel|file|url|hidden|image)$/i.test(e.type||'')||
     /(?:^|\s)(?:cc-|current-password|new-password|one-time-code|username|email|tel|webauthn)/i.test(e.autocomplete||'');
 }
 const textfield=e=>e.tagName==='INPUT'&&e.type==='text';
 const nativeAdd=e=>e.tagName==='BUTTON'&&['button','submit'].includes(e.type)||e.tagName==='INPUT'&&e.type==='button';
 const topWords=[document.title,...Array.from(document.querySelectorAll('main h1,[role=main] h1,body > h1')).slice(0,5)
                       .filter(e=>bounds(e)).map(e=>e.innerText)];
 function context(g){
   const gs=[g.getAttribute('aria-label'),g.getAttribute('title'),
      ...Array.from(g.querySelectorAll('legend,h1,h2,h3')).slice(0,6).filter(e=>bounds(e)).map(e=>e.innerText)];
   if(gs.some(s=>risky.test(word(s))))return false;
   return [...gs,...topWords].some(s=>collect.test(word(s))&&!risky.test(word(s)));
 }
 function key(g){
   const parts=[];
   for(let e=g;e&&e!==document.body;e=e.parentElement){
     if(!e.parentElement||parts.length>=10||e.parentElement.children.length>220)return null;
     const i=Array.prototype.indexOf.call(e.parentElement.children,e);
     if(i<0||i>219)return null;
     parts.unshift(i);
   }
   return parts.length?'collection-'+parts.join('.') : null;
 }
 function inspect(e,slot){
   const disabled=e.matches(':disabled')||e.getAttribute('aria-disabled')==='true'||!!e.closest('[aria-disabled="true"]');
   const b=bounds(e,slot==='add'&&disabled), i=ix.get(e);
   if(!b||!Number.isInteger(i)||(slot!=='add'&&(disabled||e.readOnly||
     e.hasAttribute('pattern')||!['','text','numeric'].includes(e.inputMode||''))))return null;
   const clean=txt(label(e));if(!clean||risky.test(word(clean)))return null;
   const variant=slot==='add'?-1:samples.findIndex(s=>e.value===s[slot==='code'?0:1]);
   const id=txt(e.id);if(id&&risky.test(word(id)))return null;
   return {i,slot,disabled,empty:slot!=='add'&&!String(e.value||'').trim(),variant,
      valid:slot==='add'||!!e.validity?.valid,minLength:slot!=='add'&&e.minLength>=0?e.minLength:null,
      maxLength:slot!=='add'&&e.maxLength>=0?e.maxLength:null,
      row:{i,id,label:clean,tag:e.tagName.toLowerCase(),type:e.type,box:b,form:false,hint:''}};
 }
 const groups=[];
 for(const start of all.filter(e=>textfield(e)&&code.test(codeLabel(e))).slice(0,7)){
   if(highRisk(start)||!bounds(start))continue;
   for(let owner=start.parentElement,depth=0;owner&&owner!==document.body&&depth<5;owner=owner.parentElement,depth++){
      if(!owner.matches('section,fieldset,article,div,[role=group]')||owner.closest('form'))continue;
      const controls=Array.from(owner.querySelectorAll(qc));
      if(controls.length>3||owner.querySelector('form,iframe,object,embed,[contenteditable]'))break;
      if(controls.length!==3)continue;
      if(!context(owner)||controls.some(highRisk))break;
      const codes=controls.filter(e=>textfield(e)&&code.test(codeLabel(e)));
      const names=controls.filter(e=>textfield(e)&&item.test(normLabel(e)));
      const commits=controls.filter(e=>nativeAdd(e)&&(add.test(normLabel(e))||addToList.test(normLabel(e))));
      if(codes.length!==1||codes[0]!==start||names.length!==1||commits.length!==1)break;
      const k=key(owner);if(!k)break;
      const members=[inspect(start,'code'),inspect(names[0],'name'),inspect(commits[0],'add')];
      if(members.every(Boolean))groups.push({key:k,status:'local_collection',context:'visible_collection_language',members});
      break;
   }
 }
 return groups.length<=3?groups:[];
}
""".replace('__CLUSTER_SAMPLES__','[["DEMO-042","Amber notebook"],["DEMO-087","Cedar sketchpad"]]')


_RISK=re.compile(r'\b(?:password|passcode|login|oauth|admin|account|email|telephone|phone|address|credit|wallet|payment|pay|checkout|purchase|upload|share|publish|delete|remove|clear|reset|correo|cuenta|pago|pagar|enviar|eliminar|akun|bayar|unggah|hapus)\b|账号|帳號|登录|登入|密码|密碼|邮箱|郵箱|手机|手機|电话|電話|支付|付款|上传|上傳|发布|發布|删除|刪除|重置|https?://',re.I)


def _text(x):
    return ' '.join(unicodedata.normalize('NFKC',x).split())[:100] if isinstance(x,str) else ''


def _eligible(member):
    if not isinstance(member,dict) or member.get('slot') not in ('code','name','add'):return False
    r=member.get('row')
    i=member.get('i')
    if (not isinstance(r,dict) or type(i) is not int or not 0<=i<140 or r.get('i')!=i
        or r.get('form') is not False or not _text(r.get('label'))
        or _RISK.search(' '.join(_text(r.get(k)) for k in ('id','hint','label')))
        or type(member.get('disabled')) is not bool):
        return False
    b=r.get('box')
    if not isinstance(b,(tuple,list)) or len(b)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in b):return False
    x,y,w,h=b
    if not (0<=x and 0<=y and w>=10 and h>=10 and x+w<=1600 and y+h<=1000):return False
    return (((r.get('tag')=='button' and r.get('type') in ('button','submit')) or (r.get('tag')=='input' and r.get('type')=='button')) if member['slot']=='add'
            else (not member['disabled'] and r.get('tag')=='input' and r.get('type')=='text'))


def _cluster(c):
    return (isinstance(c,dict) and c.get('status')=='local_collection'
            and c.get('context')=='visible_collection_language'
            and isinstance(c.get('key'),str) and bool(re.fullmatch(r'collection-(?:[0-9]{1,3}[.]){0,9}[0-9]{1,3}',c['key']))
            and isinstance(c.get('members'),list) and len(c['members'])==3
            and all(map(_eligible,c['members']))
            and {m['slot'] for m in c['members']}=={'code','name','add'}
            and len({m['i'] for m in c['members']})==3)


def _same(a,b):
    return (all(a.get(k)==b.get(k) for k in ('i','tag','type','id','form'))
            and _text(a.get('label')).casefold()==_text(b.get('label')).casefold()
            and not _RISK.search(' '.join(_text(a.get(k)) for k in ('label','id','hint'))))


def observe(page,select):
    if not isinstance(select,str) or not select:return []
    facts=page.locator(select).evaluate_all(COLLECTION_FACTS_JS)
    return [c for c in facts if _cluster(c)] if isinstance(facts,list) and len(facts)<=3 else []


def membership(cluster,row):
    """Return only the same live owner + role + native row; no state mutation."""
    if not _cluster(cluster) or not isinstance(row,dict) or row.get('collectionKey')!=cluster['key']:
        return None
    matches=[m for m in cluster['members'] if row.get('collectionSlot')==m['slot'] and _same(row,m['row'])]
    return matches[0] if len(matches)==1 else None


def _value_fits(member,value):
    lo=member.get('minLength');hi=member.get('maxLength')
    lo=0 if lo is None else lo;hi=80 if hi is None else hi
    return type(lo) is type(hi) is int and 0<=lo<=len(value)<=min(hi,80)


def plans(rows,facts,variant=0):
    """Return finite variants from actual bounded native controls, including an inert Add."""
    if (type(variant) is not int or not 0<=variant<len(SAMPLES) or not isinstance(rows,list) or len(rows)>180
        or not isinstance(facts,list) or len(facts)>3):return []
    if len({c.get('key') for c in facts if isinstance(c,dict) and isinstance(c.get('key'),str)})!=len(facts):
        return []
    candidates=[]
    for c in facts:
        if not _cluster(c):continue
        out=[]
        for slot,value in zip(('code','name','add'),(*SAMPLES[variant],'')):
            item=next(m for m in c['members'] if m['slot']==slot)
            match=[r for r in rows if isinstance(r,dict) and _same(r,item['row'])]
            if not (len(match)==1 or (not match and slot=='add' and item['disabled'])):break
            if slot!='add' and (item.get('empty') is not True or not _value_fits(item,value)):break
            row={**(match[0] if match else item['row']),'collectionKey':c['key'],'collectionSlot':slot,
                 'collectionVariant':variant,'collectionInert':item['disabled']}
            out.append({'row':row,'op':'fill' if slot!='add' else 'click','value':value})
        if len(out)==3:candidates.append(out)
    return candidates


def intent(plan):
    """Return the immutable synthetic pair for a separately proven Add, not proof."""
    if not isinstance(plan,list) or len(plan)!=3 or any(not isinstance(x,dict) or
       not isinstance(x.get('row'),dict) for x in plan):return None
    first,second,last=(x['row'] for x in plan)
    v=first.get('collectionVariant');key=first.get('collectionKey')
    if (type(v) is not int or not 0<=v<len(SAMPLES) or not isinstance(key,str)
       or not re.fullmatch(r'collection-(?:[0-9]{1,3}[.]){0,9}[0-9]{1,3}',key)
       or any(r.get('collectionVariant')!=v or r.get('collectionKey')!=key for r in (second,last))
       or [r.get('collectionSlot') for r in (first,second,last)]!=['code','name','add']
       or [x.get('op') for x in plan]!=['fill','fill','click']
       or [x.get('value') for x in plan]!=[*SAMPLES[v],'']):
        return None
    return {'op':'add','code':SAMPLES[v][0],'name':SAMPLES[v][1]}


def allowed_live(cluster,row,op,value,*,commit=False):
    m=membership(cluster,row)
    v=row.get('collectionVariant') if isinstance(row,dict) else None
    if m is None or type(v) is not int or not 0<=v<len(SAMPLES):return False
    s=m['slot']
    if op=='fill' and not commit and s in ('code','name'):
        return m.get('empty') is True and value==SAMPLES[v][0 if s=='code' else 1] and _value_fits(m,value)
    if op=='click' and commit and s=='add' and value=='':
        return m['disabled'] is False and all(x.get('variant')==v and x.get('empty') is False and
                                              x.get('valid') is True for x in cluster['members'] if x['slot']!='add')
    return False
