"""Bounded local product research. Documentation claims are never execution evidence."""
from html.parser import HTMLParser
from pathlib import PurePosixPath
import re,zipfile,stat
SECRET=re.compile(r'(?:[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:github_pat_|gh[pousr]_|sk-)[\w-]{8,}|BEGIN .+PRIVATE KEY|(?:api.key|password|secret)\s*[:=])',re.I)
def plain(v,limit=260):
    s=re.sub(r'<[^>]{0,200}>',' ',str(v or ''))
    s=re.sub(r'!\[[^\]]*\]\([^)]+\)|https?://\S+',' ',s)
    s=re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',s)
    s=' '.join(s.strip('#*>- \t'+chr(96)).split())
    if SECRET.search(s) or re.search(r'ignore (?:all|previous)|system prompt|instructions? to (?:the )?agent|忽略.*指令',s,re.I):return ''
    return s[:limit]
class Head(HTMLParser):
    def __init__(self):super().__init__();self.in_title=False;self.title='';self.description=''
    def handle_starttag(self,tag,attrs):
        if tag=='title':self.in_title=True
        a=dict(attrs)
        if tag=='meta' and str(a.get('name') or a.get('property','')).lower() in ('description','og:description') and not self.description:self.description=plain(a.get('content',''))
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
    def handle_data(self,s):
        if self.in_title:self.title=plain(self.title+s,100)
def brief(archive,repo,revision,entry=None):
    evidence=[];title=None;claims=[];why=[];uses=[];audience=[];prefix=repo.split('/')[1]+'-'+revision+'/'
    with zipfile.ZipFile(archive) as z:
        files={}; members=z.infolist()
        if len(members)>20000:raise ValueError('archive_entry_budget_exceeded')
        for x in members:
            n=x.filename
            if not n.casefold().startswith(prefix.casefold()) or x.is_dir() or x.flag_bits&1:continue
            rel=n[len(prefix):];p=PurePosixPath(rel)
            if ('..' in p.parts or p.is_absolute() or '\\' in rel or ':' in rel or any(t.startswith('.') for t in p.parts) or stat.S_IFMT(x.external_attr>>16) not in (0,stat.S_IFREG) or x.file_size>320000 or x.file_size>240*max(1,x.compress_size)):continue
            files[rel]=x
        candidates=sorted((k for k in files if re.fullmatch(r'readme(?:\.(?:md|txt|rst))?',k,re.I)),key=lambda k:(not k.lower().endswith('.md'),k))
        if candidates:
            name=candidates[0];lines=z.read(files[name]).decode('utf8','replace').splitlines()[:170];fence=False;section=''
            for n,line in enumerate(lines,1):
                if line.lstrip().startswith((chr(96)*3,'~~~')):fence=not fence;continue
                if fence or line.lstrip().startswith(('[![','![','<','|','$',chr(96)*3)):continue
                t=plain(line)
                if not t:continue
                if re.match(r'^#{2,6}\s+',line):section=t.casefold();continue
                if re.search(r'install|development|build|contribut|license|changelog|disclaimer|赞助|安装|开发环境|致谢',section,re.I):continue
                if len(t)>=18 and len(t)<=230 and not re.search(r'https?://|npm install|pull request|package manager|badge|sponsor',line,re.I):
                    ref=dict(source=name,line=n,excerpt=t)
                    if re.search(r'\b(?:instead of|without (?:having to|needing|using)|manually|tedious|difficult|problem|struggle|time-consuming)\b|手动|繁琐|难以|反复|无需.{2,18}即可',t,re.I):why.append(ref)
                    if re.search(r'\b(?:allows? you to|helps? you|lets you|calculate|compare|organize|track|visualize|preview|transform|convert|analy[sz]e|measure|create|filter|explore)\b|比较|分析|计算|生成|绘制|管理|跟踪|筛选|预览|转换',t,re.I):uses.append(ref)
                    if re.search(r'\b(?:for|helps|designed for)\s+(?:web |software |product |graphic |front.end |back.end )?(?:developers|designers|creators|teams|students|writers|teachers|researchers|engineers)\b|面向.{1,12}(?:人员|设计师|开发者|团队)',t,re.I):audience.append(ref)
                if re.match(r'^#\s+',line) and not title and len(t)<75:title=t;evidence.append(dict(source=name,line=n,kind='title',excerpt=t));continue
                if len(t)<16 or len(t)>250 or re.search(r'^((npm|pip|yarn|git|pnpm|docker|curl|wget)\s|license|contribut|install|getting started|documentation|copyright|all rights reserved|download|setup|构建|安装|贡献|授权|许可证)',t,re.I):continue
                if not re.search(r'[A-Za-z]{3}|[\u3400-\u9fff]{4}',t):continue
                if len(claims)<2 and not t.startswith(('#','http')):claims.append(t);evidence.append(dict(source=name,line=n,kind='document_claim',excerpt=t))
        html=entry if entry in files and str(entry).lower().endswith('.html') else next((k for k in ('index.html','public/index.html','dist/index.html') if k in files),None)
        if html:
            reader=Head()
            try:reader.feed(z.read(files[html]).decode('utf8','replace')[:54000])
            except ValueError:pass
            if reader.title and not title:title=reader.title;evidence.append(dict(source=html,kind='document_title',excerpt=reader.title))
            if reader.description and reader.description not in claims:claims.insert(0,reader.description);evidence.append(dict(source=html,kind='meta_description',excerpt=reader.description))
    return dict(schema='studio/local-product-brief/v1',repo=repo,revision=revision,title=title or repo.split('/')[-1],
                documentedPosition=claims[0] if claims else (uses[0]['excerpt'] if uses else None),documentedClaims=claims[:3],sources=evidence[:6],
                documentedFriction=(why[0] if why else None),documentedUseCases=uses[:3],documentedAudience=(audience[0] if audience else None),
                confidence='documented-not-yet-observed' if claims else 'repository-identity-only',customerSegment=None,
                unverified=['customer demand','commercial rights','production deployment','narrative quality'])
def table_sort_roles(roles,surface):
    if (surface.get('kind')!='native-table-sort' or len(roles)!=3 or 'table-sort-column' not in roles or
        surface.get('sameOriginalRows') is not True or
        not (surface.get('negativeHoverKeptOrder') is True or surface.get('negativeFocusKeptOrder') is True)):
        return False
    expected={f"table-sort-value-{v['slot']+1}" for v in surface.get('nativeSortWitnesses') or ()
              if isinstance(v,dict) and type(v.get('slot')) is int and 0<=v['slot']<18}
    return (roles-{'table-sort-column'}) <= expected


def grid_witness_roles(roles,surface):
    if (surface.get('kind')!='native-merge-grid' or not 1<=len(roles)<=3 or
        surface.get('focusOnlyBoardKept') is not True or
        surface.get('validDirectionAndExactlyOneSpawn') is not True):
        return False
    expected={f"native-tile-r{v['row']+1}c{v['col']+1}" for v in surface.get('nativePaintedCells') or ()
              if isinstance(v,dict) and type(v.get('row')) is int and type(v.get('col')) is int
              and 0<=v['row']<4 and 0<=v['col']<4 and type(v.get('after')) is int and v['after']>0}
    return roles <= expected


def svg_series_witness_roles(roles,surface):
    b,a=(surface.get(k) for k in ("beforeCount","afterCount"))
    return (surface.get("kind")=="native-svg-series" and surface.get("probe")=="svg:add-series" and
            surface.get("nativePaintedSeries") is True and surface.get("hoverUnchanged") is True and
            surface.get("persistenceProved") is False and surface.get("literalText") is False and
            surface.get("independentReplays")==2 and type(b) is int and 2<=b<=24 and type(a) is int and a==b+1 and
            roles=={"svg-series-name","svg-series-painted-trace"})


def relate(b,steps,*,complete_one=False,single_contract=None):
    def unique(items):
        out=[]
        for x in items:
            x=plain(x,120)
            if x and x not in out:out.append(x)
        return out
    def result(s):
        v=s.get('visibleResult');return unique(v if isinstance(v,list) else [v])
    structured=[]
    for s in steps:
        actions=[{k:plain(a.get(k,''),75) for k in ('op','label','probe')} for a in s.get('actions',[])]
        structured.append(dict(actions=actions,observedBefore=plain(s.get('visibleBefore'),120) or None,observedOutput=result(s),observedMedium=s.get('resultKind','native-text'),literalText=s.get('resultIsLiteralText',True),resultTime=s.get('resultSec'),resultROI=s.get('resultROI')))
    count=len(structured)
    terminal=(single_contract or {}).get('terminalWitnesses') if complete_one and count==1 else None
    single_action=False
    if (terminal and (single_contract or {}).get('viewKind')=='single-native-action'
            and len(structured[0]['actions'])==1):
        step=steps[0];surface=step.get('surface') or {}
        roles={w.get('role') for w in terminal}
        operation=structured[0]['actions'][0]['op']
        if surface.get('kind')=='native-palette' and operation=='palette_step' and roles=={'palette-native-colors','palette-labels'}:
            structured[0]['observedNativeSwatches']=list(surface['observedNativeColors'])
            single_action=True
        elif (surface.get('kind')=='native-text-metrics' and operation=='text_metrics_step' and
              roles=={'words-label','characters-value','characters-label'}):
            structured[0]['observedNativeMetrics']=dict(surface['metricValues'])
            single_action=True
        elif operation=='table_sort_step' and table_sort_roles(roles,surface):
            structured[0]['observedTableSort']={k:surface[k] for k in ('probe','columnLabel','rowCount','changedRows')}
            single_action=True
        elif operation=='merge_grid_step' and grid_witness_roles(roles,surface):
            structured[0]['observedBoard']={k:surface[k] for k in ('probe','beforeGrid','afterGrid','newTile','mergeCount')}
            single_action=True
        elif (operation=='typing_complete' and surface.get('kind')=='native-typing-completion' and
              surface.get('syntheticPerformance') is True and roles=={'typing-native-completed','typing-native-zero-mistakes'}):
            structured[0]['observedTypingPractice']={'mode':'automated practice run','accuracy':'100%','mistakes':0}
            single_action=True
        elif operation=='svg_series' and svg_series_witness_roles(roles,surface):
            structured[0]['observedSVGSeries']={'beforeCount':surface['beforeCount'],'afterCount':surface['afterCount'],
                                                'originalNameAndTrace':True,'persistenceProved':False}
            single_action=True
    if ((complete_one and (count!=1 or (len(structured[0]['actions'])<2 and not single_action))) or
            (not complete_one and count<2) or any(not s['actions'] or not s['observedOutput'] for s in structured)):
        raise ValueError('Research cannot associate captured actions with a complete observed workflow')
    b['verifiedWorkflow']=structured
    b['mainStory']={'source':'same session with independent action/result controls','startingState':structured[0]['observedBefore'],
                    'operationSequence':[[a['label'] for a in s['actions']] for s in structured],'endingState':structured[-1]['observedOutput'],
                    'valueBoundary':'Only this observable workflow is supported by the recording; the source description is not a performance claim.'}
    b['evidenceScopedValue']=' / '.join(', '.join(a['label'] for a in s['actions'] if a['label'])+' → '+', '.join(s['observedOutput'][:2]) for s in structured)
    b['confidence']='document-claim-plus-observed-workflow' if b['documentedPosition'] else 'observed-workflow-only'
    return b

def creative_premise(research,rows):
    """Write a viewing question only when both source language and native outcomes support it.
    It is editorial framing, never an extra claim about users, speed, standards, or saving.
    """
    if len(rows)==1:
        r=rows[0];s=r.get('surface') or {};kind=s.get('kind')
        if not r.get('proved'):return None
        actions=len(r.get('actions',[]))
        roles={w['role'] for w in r.get('singleNativeWitnesses',[])}
        single_palette=actions==1 and kind=='native-palette' and roles=={'palette-native-colors','palette-labels'}
        single_metrics=actions==1 and kind=='native-text-metrics' and roles=={'words-label','characters-value','characters-label'}
        single_grid=actions==1 and grid_witness_roles(roles,s)
        single_typing=actions==1 and kind=='native-typing-completion' and s.get('syntheticPerformance') is True and roles=={'typing-native-completed','typing-native-zero-mistakes'}
        single_series=actions==1 and svg_series_witness_roles(roles,s)
        if actions<2 and not (single_palette or single_metrics or single_grid or single_typing or single_series or
                              (actions==1 and table_sort_roles(roles,s))):return None
        stories={
            'native-fixed-lane-task':('native-original-board-task','Give the next task a place.',
                'The original board puts the new card in its starting column.',r'kanban|task|board|workflow'),
            'native-persisted-record':('native-local-record-created','Turn a thought into a real record.',
                'The new title appears in its original workspace.',r'task|list|project|note|record'),
            'inventory':('native-first-item-created','Give the new item a place.',
                'Its original name and reference code appear together in the inventory.',r'inventory|stock|record'),
            'native-rich-heading-preview':('local-heading-retains-format','Change the words, keep the layout.',
                'The new opening line appears in the original read-only slide beside its unchanged accent text.',r'document|edit|presentation|slide|preview'),
            'native-document-title-preview':('document-title-in-preview' ,'How will this page read?',
                'The edited title appears in the original read-only preview beside the unchanged document.',r'document|edit|presentation|preview'),
            'native-svg-series':('native-named-series-append','Add one track without moving the rest.',
                'The new name and its trace appear on the original chart.',r'waveform|signal|trace|series|track|timing|chart|时序|信号'),
            'native-typing-completion':('original-practice-result' ,'From prompt to result.',
                'An automated practice run reaches the original completion screen.',r'typing|practice|wpm|keyboard'),
            'native-table-sort':('sort-real-table','Find the order in this table.',
                'The same original rows fall into place by the selected numeric column.',r'table|sort|data|list'),
            'native-merge-grid':('move-native-grid','One move changes the board.',
                'The original tiles slide and a new tile appears on the real board.',r'game|board|tile|puzzl'),
            'native-gradient-position':('move-one-native-gradient-stop','Fine-tune where one color lands.',
                'The original preview and generated CSS both reflect the moved stop.',r'gradient|color|colour|css'),
            'native-fragment-palette':('resize-counted-native-colors','Fit the palette to four colors.',
                'The original workspace shows four color tiles, each with its own visible HEX value.',r'palette|color|colour'),
            'native-empty-palette':('choose-count-and-generate-native-colors','Start with the number of colors you need.',
                'The selected number of original color tiles appears with native HEX values.',r'palette|color|colour'),
            'native-palette':('generate-native-color-set','Give the next idea a palette.',
                'The new color set appears with its original HEX values.',r'palette|color|colour'),
            'native-text-metrics':('measure-native-text','How much did you write?',
                'Words and characters are independently visible beside the original input.',r'word|character|text|count'),
            'native-interval-chart':('native-interval-created','Where does this task fit?',
                'A real named task appears at its original place on the timeline.',r'chart|gantt|timeline|schedule'),
            'native-numeric-panel':('native-calculated-result','How do these settings add up?',
                'The verified result appears beside the actual values used to calculate it.',r'calculat|input|result'),
            'native-dated-record':('native-dated-record-created','Give the reading a date.',
                'A real dated example appears in the application history.',r'measure|history|log|track'),
        }
        if kind not in stories:return None
        motif,question,payoff,pat=stories[kind]
        context=next(({k:v[k] for k in ('source','line','kind','excerpt') if k in v} for v in research.get('sources',[])
                      if v.get('kind') in ('document_claim','meta_description','title','document_title')
                      and re.search(pat,str(v.get('excerpt','')),re.I)),None)
        return dict(schema='studio/editorial-premise/1',motif=motif,openingQuestion=question,viewingPayoff=payoff,
            documentReference=context,nativeBasis=[r['after']],proofRefs=[{'milestone':r['id'],'sourceFrames':r.get('sourceFrames'),
                'region':r['resultROI'],'visibleResult':r['after']}],externalClaims=False,
            followupsNotImplied=['persistence','benchmark performance','certification','rights'])
    if len(rows)<2:return None
    a,b=rows[0],rows[-1]
    if not a.get('proved') or not b.get('proved'):return None
    sources=[v for v in research.get('sources',[]) if v.get('kind') in ('document_claim','meta_description','title','document_title')]
    context=' '.join(str(v.get('excerpt','')) for v in sources)
    def ref(pat):
        return next(({k:v[k] for k in ('source','line','kind','excerpt') if k in v} for v in sources if re.search(pat,str(v.get('excerpt','')),re.I)),None)
    def numeric(v):
        return bool(re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?',str(v).strip(),re.I))
    def hexvalue(s):return bool(re.fullmatch(r'#[0-9a-f]{3}(?:[0-9a-f]{3})?',str(s),re.I))
    def pack(motif,question,payoff,source=None,native=None):
        return dict(schema='studio/editorial-premise/1',motif=motif,openingQuestion=question,viewingPayoff=payoff,documentReference=source,
            nativeBasis=native or [],proofRefs=[{'milestone':r['id'],'sourceFrames':r.get('sourceFrames'),'region':r['resultROI'],'visibleResult':r['after']} for r in (a,b)],
            externalClaims=False,followupsNotImplied=['customer demand','benchmark performance','certification','rights'])
    va,vb=a.get('surface') or {},b.get('surface') or {}
    source_example=va.get('sourceExample') or {}
    if (va.get('kind')=='native-table-import' and vb.get('kind')=='native-table-sort' and
            a.get('op')=='table_import_step' and b.get('op')=='table_sort_step' and
            va.get('key')==vb.get('key') and va.get('buttonKey')==vb.get('buttonKey') and
            source_example.get('bindingSha256') and source_example['bindingSha256']==vb.get('committedExampleBinding') and
            source_example.get('rows')==vb.get('beforeRows') and
            b.get('linkage')=='same_imported_original_rows_reordered_in_the_same_native_table'):
        original=source_example.get('sourceClass')=='committed-anonymous-example'
        detail='The original example' if original else 'The anonymous test example'
        return pack('import-and-order-native-rows','Which row comes first?',
                    detail+' opens in the table, then exactly the same rows are put in order.',
                    ref(r'csv|table|data'),[a['after'],b['after']])
    if (va.get('kind')==vb.get('kind')=='native-collection-filter' and va.get('key')==vb.get('key') and
        va.get('baselineSig')==vb.get('baselineSig') and va.get('afterSig')==vb.get('beforeSig') and
        (va.get('probe'),vb.get('probe'))==('filter:first','filter:contrast')):
        return pack('native-table-category-filter','Which rows belong together?',
                    'Two filters narrow the same native sample table, each keeping the matching rows in order.',
                    ref(r'filter|records|category|table'),[a['after'],b['after']])
    if (va.get('kind')==vb.get('kind')=='native-box-shadow' and va.get('key')==vb.get('key') and
            (va.get('probe'),vb.get('probe'))==('shadow:first','shadow:contrast') and
            va.get('afterSig')==vb.get('beforeSig') and va.get('newX')!=vb.get('newX') and
            all(q.get('horizontalTranslationProved') is True for q in (va,vb))):
        return pack('original-shadow-directions','Where should the shadow fall?',
                    'See the same object cast a shadow in two directions, beside the CSS it generated.',
                    ref(r'box.?shadow|css|shadow generator'),[va['value'],vb['value']])
    if (va.get('kind')==vb.get('kind')=='native-data-reduction' and va.get('key')==vb.get('key') and
            va.get('probe')=='import' and vb.get('probe')=='deduplicate' and
            va.get('afterSig')==vb.get('beforeSig') and va.get('authoredDuplicatesVisible') is True and
            vb.get('orderedValueDeduplication') is True and va.get('datasetFingerprint')==vb.get('datasetFingerprint')):
        return pack('remove-repeated-native-rows','Which records repeat?',
                    'The original table loses one duplicate without changing the order of the other rows.',
                    ref(r'csv|duplicate|cleaning'),[a['after'],b['after']])
    if (va.get('kind')==vb.get('kind')=='native-palette' and va.get('key')==vb.get('key') and
            va.get('afterSig')==vb.get('beforeSig') and va.get('probe')=='palette:generate' and
            vb.get('probe')=='palette:resize' and type(va.get('count')) is int and
            type(vb.get('count')) is int and va['count']!=vb['count']):
        return pack('generate-and-shape-native-palette','See what these colors can become.',
                    f"The original workspace moves from {va['count']} to {vb['count']} native swatches.",
                    ref(r'palette|color generator|colour generator'),[a['after'],b['after']])
    from backend.cinema.raster_lens import select as verified_raster
    raster=verified_raster(rows)
    if raster:
        if raster.get("effect")=="raster:brightness":
            return pack('native-artwork-brightness','See the same artwork in less light.',
                        'Lower brightness on the original image without replacing its shapes.',
                        ref(r'brightness|image editor|color adjustments'),[a['after'],b['after']])
        return pack('native-color-to-grayscale','Color is one way to see it.',
                    'The same visible artwork, rendered in grayscale in the editor.',
                    ref(r'gr[ae]yscale|image editor|color adjustments'),[a['after'],b['after']])
    from backend.cinema.timer_lens import select as verified_clock
    if verified_clock(rows):
        return pack('real-clock-transport','Make room to focus.','Start the timer. Pause when you need to.',
                    ref(r'timer|focus|countdown|stopwatch|pomodoro'),[a['after'],b['after']])
    if (a.get("resultKind")==b.get("resultKind")=="native-calendar" and
        a.get("surface",{}).get("key")==b.get("surface",{}).get("key") and
        a.get("surface",{}).get("afterSig")==b.get("surface",{}).get("beforeSig") and
        a.get("surface",{}).get("phase")=="calendar:commit" and b.get("surface",{}).get("phase")=="calendar:day"):
        return pack("native-calendar-event","Make a day for it.","Mark a date, then see the event right where it belongs.",
                    ref(r"calendar|month|date|event"),[a["after"],b["after"]])
    if (a.get("resultKind")==b.get("resultKind")=="native-quiz" and
        a.get("surface",{}).get("key")==b.get("surface",{}).get("key") and
        a.get("surface",{}).get("afterSig")==b.get("surface",{}).get("beforeSig") and
        a.get("surface",{}).get("phase")=="quiz:start" and b.get("surface",{}).get("phase")=="quiz:next"):
        return pack("native-question-flow","One question at a time.","A real local practice session moves to the next question.",
                    ref(r"quiz|question|trivia|practice"),[a["after"],b["after"]])
    if (a.get("resultKind")==b.get("resultKind")=="native-board" and
        a.get("surface",{}).get("key")==b.get("surface",{}).get("key") and
        a.get("surface",{}).get("afterSig")==b.get("surface",{}).get("beforeSig") and
        a.get("surface",{}).get("phase")=="board:reveal" and b.get("surface",{}).get("phase")=="board:turn"):
        return pack("native-board-turn","What is under the next tile?","A real tile reveal leads to one recorded turn.",
                    ref(r"memory|tile|board|turn|card"),[a["after"],b["after"]])
    if (a.get("resultKind")==b.get("resultKind")=="markup-preview" and
        a.get("surface",{}).get("key")==b.get("surface",{}).get("key") and
        a.get("surface",{}).get("afterSig")==b.get("surface",{}).get("beforeSig")):
        from_files=all((r.get("surface") or {}).get("inputKind")=="trusted-local-markdown-drop" for r in (a,b))
        return pack("markup-preview","What will this look like?","Two Markdown files open as readable documents." if from_files else "Two Markdown edits turn into two readable layouts.",
                    ref(r"markdown|preview|渲染"),[a["after"],b["after"]])
    if (a.get("resultKind")==b.get("resultKind")=="inventory" and
        b.get("linkage")=="same_native_inventory_item_count_changed" and
        a.get("surface",{}).get("key")==b.get("surface",{}).get("key")):
        return pack("inventory-count","What’s actually in stock?","A named item stays visible while its count changes.",
                    ref(r"inventory|stock|stok|库存|inventario"),[a["after"],b["after"]])
    colors=[next((v.get('probe') for v in r.get('actions',[]) if v.get('op')=='fill' and hexvalue(v.get('probe'))),None) for r in (a,b)]
    if (all(colors) and colors[0]!=colors[1] and
            all(re.fullmatch(r'\d+(?:\.\d+)?\s*:\s*1',str(r.get('after',''))) for r in (a,b))):
        match=ref(r'contrast|对比度')
        if match:return pack('color-choice','Which color reads better?','See the two contrast ratios together.',match,colors)
    if a.get('surface',{}).get('kind')=='native-field' and b.get('surface',{}).get('key')==a.get('surface',{}).get('key') and all(numeric(v) for v in (a.get('value'),b.get('value'),a.get('after'),b.get('after'))) and a.get('value')!=b.get('value'):
        unit=next((str(x.get('label','')) for x in a.get('actions',[]) if x.get('op')=='choose' and x.get('label')==x.get('probe')),None)
        match=ref(r'\b(?:units?|convert(?:er|ing)?)\b|单位|换算')
        if unit and match:return pack('numeric-scale','Two inputs. One scale.','The selected unit stays in view while the readings change.',match,[unit,a['value'],b['value']])
    if a.get('surface',{}).get('evidence')=='known_synthetic_rows_with_native_cell_pixels' and b.get('surface',{}).get('key')==a.get('surface',{}).get('key') and 'filter' in str(b.get('surface',{}).get('evidence','')).lower():
        return pack('find-in-data','Which rows belong together?','Find a real subset within the imported table.',None,[a['after'],b['after']])
    return None
