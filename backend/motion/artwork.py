"""Bounded vector artwork. No SVG, URLs, external fonts, or executable scripts."""
import re,math,json
from pathlib import Path
from functools import lru_cache
@lru_cache(None)
def library():return json.loads((Path(__file__).resolve().parents[1]/'editing/lucide.json').read_text('utf8'))
from backend.core import save

BRIEF="""你是产品广告的动态图形插画师。把给定每一幕的意图画成精致且能一眼辨识的物体。给所有画面一次性设计一组共用的彩色矢量插图，随后画出各自的运动。只返回JSON。
{"sprites":{"英文短名":[["rect",0,6,15,88,70,12],["circle",3,50,50,26],["line",1,6,35,50,47,62,68,37]]},"cues":{"镜头编号":[{"id":"英文短名","keys":[[0,20,50,35,-10],[45,50,50,60,5],[100,70,50,40,0]],"trail":true}]}}
sprites 每个图100x100画布，独立主体、透明底。绘图按层叠加。颜色可以用索引0主色1对比色2强调3瓷白4墨黑，或直接用六位HEX。rect 颜色 x左 y上 宽 高 圆角；circle 颜色 中心x 中心y 半径；oval 颜色 x左 y上 宽 高；poly 颜色 x1 y1 x2 y2 x3 y3 ...封闭多边形；line 颜色 线宽 x1 y1 x2 y2...圆头折线；ring 颜色 线宽 中心x 中心y 半径。轮廓大胆，层次分明，有主部件、质感细节和高光，利用大面积色块和负空间。最多10个图每个5-17层。拒绝方块占位、堆卡片、文字、虚构产品界面、品牌LOGO。不要照抄示例。强烈优先使用专业轮廓，渲染器自动增加材质、投影和透视。你可以选择可用的mark作为整个sprite，例如 "pointer":[["mark","mouse-pointer-2",0,"metal"]]，数组为mark、图标名称、颜色、材质。metal为立体彩色金属镂空线条、disc为彩色透镜上瓷白浮雕、chrome为抛光银色线条。marks列出可用名称。复杂的对象尤其手指和工具一律用mark而非自绘。为主体搭配原创的图形结构和背景运动，拒绝每件都用disc，拒绝大面积方框。图形尽量填满画布。
cues的键为给出的原镜头编号字符串。每镜2-7个演员，按从远到近绘制，id复用sprites的名字。keys为按时间升序的关键帧序列，每帧 [时间0至100,中心X画宽百分比,中心Y画高百分比,物件最大边占画面高度百分比,旋转度数]。尺寸0表示消失，越界表示从画外进入，时间外保持首末姿态。渲染器自动平滑运动。trail可选，仅快速运动物体打开光迹。可选repeat整数2-12让同一件东西复制成列沿同一条路径错时飞过。给关键动作至少三帧。每镜首尾保持明确焦点，镜内至少一次明显尺度反差。若两个主体同屏，中心距超过画宽的38%，在交接瞬间缩小离场的物体。空出负空间。让物件之间真的发生作用，镜头开始和结束必须有大主体，至少一件尺寸55-88，利用前景超大特写和遮挡，每幕要有一个主物确实移动或改变尺度，避免静态居中，避免多个图形重叠遮挡导致看不清。保持视觉简洁，不要给物件描大粗边，不要用随意折线画人体或手，不要每镜都让手或箭头指。请尽可能使用精准的mark，每一幕有独立构图和完整运动，避免散落小图标。事件发生在hit时刻；设计镜间接力，重复物件沿用同一个id。避免同一运动重复，禁止把每镜都设计成几个图标向中间汇聚。"""
def n(v,lo,hi,default=0):
    try:v=float(v)
    except (ValueError,TypeError,OverflowError):return default
    return max(lo,min(hi,v)) if math.isfinite(v) else default

def artwork(data):
    if not isinstance(data,dict):return {},{}
    sprites={};cues={}
    for key,items in list((data.get('sprites') if isinstance(data.get('sprites'),dict) else {}).items())[:12]:
        if not isinstance(items,list):continue
        layers=[]
        for row in items[:22]:
            if not isinstance(row,list):continue
            if len(row)>=3 and row[0]=='mark':
                name=str(row[1]).lower().replace('_','-')
                tone=str(row[2]).lstrip('#')
                if name in library() and re.fullmatch('[0-4]|[a-fA-F0-9]{6}',tone):
                    layers=[['mark',tone,name,'disc' if 'disc' in row else 'chrome' if 'chrome' in row else 'metal']]
                    break
            if len(row)<5:continue
            tag=str(row[0]);ink=str(row[1]).lstrip('#')
            if not re.fullmatch('[0-4]|[a-fA-F0-9]{6}',ink):continue
            sizes=dict(rect=5,circle=3,oval=4,ring=4,line=5,poly=6)
            if tag not in sizes or len(row)-2<sizes[tag]:continue
            coords=[n(k,-50,150) for k in row[2:39]]
            if tag in ('line','poly'):
                if len(coords)%2!=(tag=='line'):coords.pop()
            else:coords=coords[:sizes[tag]]
            layers.append([tag,ink,*coords])
        if layers:sprites[str(key)]=layers
    if isinstance(data.get('cues'),dict):
        for k,actors in list(data['cues'].items())[:30]:
            if not isinstance(actors,list):continue
            cast=[]
            for row in actors[:9]:
                if not isinstance(row,dict) or str(row.get('id')) not in sprites:continue
                poses={}
                if not isinstance(row.get('keys'),list):continue
                for f in row['keys'][:14]:
                    if not isinstance(f,list) or len(f)<4:continue
                    t=n(f[0],0,100)
                    poses[t]=[t,n(f[1],-150,250),n(f[2],-150,250),n(f[3],0,240),n(f[4] if len(f)>4 else 0,-1440,1440)]
                if len(poses)>0:
                    cast.append(dict(id=str(row['id']),keys=[poses[t] for t in sorted(poses)],trail=row.get('trail') is True,repeat=int(n(row.get('repeat'),1,12,1))))
            if cast:cues[str(k)]=cast
    return sprites,cues

def collect(results):
    """Resolve local sprite names within one batch, so separate calls cannot overwrite one another."""
    out=dict(cues={},sprites={})
    for data in results:
        sprites,cues=artwork(data)
        for k,cast in cues.items():
            if not visible(cast):continue
            local=[]
            for actor in cast:
                name=actor['id']
                item=sprites[name]
                import hashlib
                sid=hashlib.sha256(json.dumps(item,sort_keys=True).encode()).hexdigest()[:16]
                out['sprites'][sid]=item
                local.append(dict(actor,id=sid))
            out['cues'][k]=local
    return out

def draw_score(run,agent,design):
    scenes=design['studio']['scenes']
    wants={str(i):dict(hit=round(r['event']*100),painting=r['action'],stage=r['style']) for i,r in enumerate(scenes) if r['op']=='canvas'}
    if not wants:return {}
    marks='''activity alarm-clock anchor aperture archive arrow-down arrow-left arrow-right arrow-up audio-lines axe badge-check bell binary blocks bolt book-open bookmark bot box boxes braces brain briefcase brush bug calculator calendar calendar-check calendar-clock camera chart-column chart-pie check chevron-right chip circle-check circle-x clipboard clock cloud cloud-download cloud-upload code code-xml cog columns-3 command compass contrast copy cpu credit-card database delete disc-3 download droplet earth ellipsis envelope eraser eye feather file file-archive file-audio file-chart-column file-check file-code file-image file-json file-key file-lock file-search file-text files film filter fingerprint flag flower focus folder folder-closed folder-open folder-search folder-sync frame funnel gallery-horizontal gauge gem ghost gift git-branch git-commit-horizontal git-merge git-pull-request globe gpu grid-3x3 hand hard-drive hash headphones heart highlight history home hourglass image image-plus images inbox infinity key keyboard languages laptop layers layout-grid leaf lightbulb link link-2 list list-checks list-filter loader lock lock-open log-in log-out mail map map-pin maximize megaphone message-circle message-square mic monitor monitor-play moon mouse mouse-pointer-2 mouse-pointer-click move music network newspaper package paintbrush palette panels-top-left paperclip pause pen pencil pencil-ruler phone pie-chart pin plane play plug plus pocket power printer puzzle qr-code quote radar radio refresh-cw repeat rocket rotate-cw route rows-3 ruler save scale scan scan-line scan-search scissors screen-share search search-check send server settings share-2 shield shield-check shuffle signal sliders-horizontal smartphone sparkles square-terminal star sun sunrise switch-camera table tablet tag target terminal text timer toggle-left toggle-right trash-2 triangle-alert trophy type undo-2 unlink upload user users video volume-2 wand wand-sparkles watch waves wifi workflow wrench x zap zoom-in zoom-out'''.split()
    answers=[]
    names=list(wants)
    for offset in range(0,len(names),3):
        pending=names[offset:offset+3]
        for attempt in range(3):
            selected={k:wants[k] for k in pending}
            request=dict(marks=[n for n in marks if n in library()],story=design['studio']['story'],
                         palette=design['studio']['palette'],shots=selected)
            instructions=BRIEF+' 每幕最多3件。全部画面最多6张图。大部分主体只用mark。禁止随意折线、拟人和杂乱拼贴。让物件跨越整个画面，旋转、聚合、拆解、错落对齐，能一眼识别物件表达的含义。只给指定编号。'
            if attempt:
                instructions+=' 上次绘制缺失，改用简短方案，只能用提供列表中的mark，不允许自绘。至少一个主体始终在中央可见。'
            try:
                result=agent.ask('ART',instructions,request,'美术 · 分层绘制 '+','.join(pending),6800)
            except ValueError as err:
                if '连接失败' not in str(err) or attempt==2:raise
                continue
            answers.append(result)
            out=collect(answers)
            pending=[k for k in pending if k not in out['cues']]
            if not pending:break
        if pending:raise ValueError('插画缺少可见动作，请重绘 '+','.join(pending))
    save(run.path/'artwork.json',out)
    return out

def pose(keys,t):
    if t<=keys[0][0]:return keys[0][1:]
    for a,b in zip(keys,keys[1:]):
        if t<=b[0]:
            v=(t-a[0])/(b[0]-a[0])
            u=v*v*(3-2*v)
            return [x+(y-x)*u for x,y in zip(a[1:],b[1:])]
    return keys[-1][1:]

def visible(cast):
    return all(any(-4<x<104 and -5<y<105 and w>14 for x,y,w,_ in (pose(actor['keys'],t) for actor in cast)) for t in (13,34,54,78,89))

def attach(design,data):
    sprites,cues=data.get('sprites',{}),data.get('cues',{})
    design['studio']['sprites']=sprites
    for i,r in enumerate(design['studio']['scenes']):
        if r['op']=='canvas':
            r['cast']=cues[str(i)]
    return design
