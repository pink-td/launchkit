"""Compile a bounded Python expression language to frame-independent IR.
No generated function, attribute, import or bytecode is ever executed.
"""
import ast, math, operator, re
from dataclasses import dataclass
OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.Mod:operator.mod,ast.FloorDiv:operator.floordiv}
FN={k:getattr(math,k) for k in ('cos','sin','sqrt','atan2','floor','ceil')}
FN.update(abs=abs,min=min,max=max,str=str,int=int)
SHAPES='type mono count mark prism photo focus parcel orb disc ring bar pin sheet folder key gem arrow'.split()
LAYOUT='grid row scatter orbit tunnel wave stack fan stream spiral split'.split()
def require(v,reason):
    if not v:raise ValueError(reason)
def num(x,lo=-100000,hi=100000):
    require(type(x) in (float,int) and lo<=x<=hi,'number outside bounds')
    return round(x,5)
def string(s,size=64):
    require(type(s)==str and 0<len(s)<=size and s.isprintable(),'invalid or too long string')
    return s
def color(s):
    if s=='-':return 'FFFFFF'
    s=string(s).lstrip('#')
    if len(s)==3:s=''.join(c*2 for c in s)
    require(re.fullmatch('[0-9a-fA-F]{6}',s),'use 6 hexadecimal digits')
    return s.upper()
def seq(s):
    require(type(s) in (list,tuple),'expected tuple')
    return s
def expand(keys):
    if len(keys)==1 and seq(keys[0]) and isinstance(keys[0][0],(tuple,list)):return keys[0]
    return keys
class Compiler:
    def __init__(self,duration,assets):
        self.d=num(duration,1,90)
        self.assets={a['name'].split('.')[0]:a for a in assets}
        self.env={'pi':math.pi,'D':self.d}
        self.ir=dict(version=1,nodes=[],links=[],world=[],camera=[],sounds=[],ink={},duration=self.d)
        self.cuts=[];self.start=0;self.end=self.d;self.names=set();self.ambiguous=set();self.budget=32000;self.total=0;self.keycount=0
    def tick(self):
        self.budget-=1
        require(self.budget>0,'program budget exceeded')
    def value(self,n):
        self.tick()
        if isinstance(n,ast.Constant):
            return (string(n.value,120) if n.value else '') if type(n.value)==str else num(n.value)
        if isinstance(n,ast.Name) and n.id in self.env:return self.env[n.id]
        if isinstance(n,(ast.Tuple,ast.List)):
            require(len(n.elts)<=90,'sequence too long')
            return tuple(self.value(e) for e in n.elts)
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            return num(self.value(n.operand))*(-1 if isinstance(n.op,ast.USub) else 1)
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:
            a,b=self.value(n.left),self.value(n.right)
            if type(a)==type(b)==str and isinstance(n.op,ast.Add):return string(a+b,100)
            return num(OPS[type(n.op)](num(a),num(b)))
        if isinstance(n,ast.Subscript):
            return seq(self.value(n.value))[int(num(self.value(n.slice)))]
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in FN and not n.keywords:
            v=FN[n.func.id](*(num(self.value(e)) for e in n.args))
            return string(v) if type(v)==str else num(v)
        raise ValueError('disallowed expression '+type(n).__name__)
    def execute(self,n):
        self.tick()
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
            self.env[n.targets[0].id]=self.value(n.value);return
        if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and not n.orelse:
            c=n.iter
            require(isinstance(c,ast.Call) and isinstance(c.func,ast.Name) and c.func.id=='range' and not c.keywords,'range loops only')
            it=range(*(int(num(self.value(x))) for x in c.args));require(len(it)<=160,'loop limit')
            for i in it:
                self.env[n.target.id]=i
                for line in n.body:self.execute(line)
            return
        require(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call),'only SDK calls, assignment and range')
        c=n.value
        require(isinstance(c.func,ast.Name) and not c.keywords,'plain calls only')
        name=c.func.id
        args=[self.value(e) for e in c.args]
        if name=='cut':
            require(len(args) in (3,4,5),'cut(start,base,light,style,transition)')
            t,c,l,*style=args;self.start=num(t,0,self.d)
            self.end=next((p for p in self.cuts if p>self.start),self.d)
            self.ir.setdefault('lenses',[]).append([])
            self.stage(0,c,l,style[0] if style else 'silk')
            self.ir.setdefault('cuts',[]).append([self.start,style[1] if len(style)>1 and style[1] in ('match','pull','wipe','push','iris','cut','whip','flash') else 'cut'])
            return
        if name=='put':self.node(1,*args)
        elif name=='many':self.node(*args)
        elif name=='trace':
            target,c,w,s,e=args
            start,end=self.time(s),self.time(e)
            ids=[o for o in self.ir['nodes'] if o['id'].split('#')[0]==target and o['keys'][0][0]<=start and end<=o['keys'][-1][0]]
            index=None
            if not ids and type(target)==str:
                matches=[]
                for o in self.ir['nodes']:
                    if o['n']<=1 or not o['keys'][0][0]<=start<end<=o['keys'][-1][0]:continue
                    prefix=o['id'].split('#')[0]
                    if not target.startswith(prefix):continue
                    suffix=target[len(prefix):]
                    if re.fullmatch(r'_?[0-9]{1,3}',suffix):
                        # Canonical zero-based _i index or human ordinal 1...n.
                        i=int(suffix.lstrip('_'))-(0 if suffix.startswith('_') else 1)
                        if 0<=i<o['n']:matches.append((o,i))
                if len(matches)==1:
                    obj,index=matches[0]
                    ids=[obj]
            require(len(ids)==1 and (ids[0]['n']==1 or index is not None) and start<end,'trace must reference a visible single object or many member id_0, id_1, ...')
            trails=self.ir.setdefault('trails',[])
            require(len(trails)<18,'too many traces')
            trails.append([ids[0]['id'],color(c),num(w,1,96),start,end,self.end]+([] if index is None else [index]))
        elif name in ('cam','stage','hit','link','ink'):
            {'cam':self.cam,'stage':self.stage,'hit':self.hit,'link':self.link,'ink':self.ink}[name](*args)
        else:raise ValueError('unknown SDK call '+name)
    def time(self,t):
        if self.cuts:return round(self.start+(self.end-self.start)*num(t,0,1),5)
        return num(t,0,self.d)
    def stage(self,t,c1,c2,mode='silk'):
        require(mode in ('silk','paper','halo','beam','studio','night','mesh'),'stage style')
        self.ir['world'].append([self.time(t),color(c1),color(c2),mode])
    def cam(self,t,x,y,z=1,roll=0):
        key=[self.time(t),num(x),num(y),num(z,.12,8),num(roll,-360,360)]
        self.ir['camera'].append(key)
        if self.cuts:self.ir['lenses'][-1].append(key)
    def hit(self,t,s,g=.25):
        s={'pluck':'ping','bell':'ping','snap':'switch','impact':'drop','swoosh':'sweep','type':'key','click':'tap','whoosh':'sweep','pop':'ping','rise':'reverse','chime':'win'}.get(s,s)
        require(s in ('tap','tick','key','press','ping','drop','slide','sweep','win','switch','reverse','stop'),f'unknown hit {s}; use tap,tick,key,press,ping,drop,slide,sweep,win,switch,reverse,stop')
        self.ir['sounds'].append(dict(time=self.time(t),action=s,gain=num(g,0,1)))
    def link(self,a,b,c,start,end,weight=6):
        self.ir['links'].append([string(a),string(b),color(c),self.time(start),self.time(end),num(weight,1,70)])
    def ink(self,name,*parts):
        name=string(name)
        require(0<len(parts)<=36 and len(self.ir['ink'])<12,'ink layer budget')
        out=[]
        for index,part in enumerate(parts,1):
            require(len(seq(part))>=3,'ink needs shape,color,coordinates')
            k,c,*pts=part
            if k=='rect' and len(pts)==5:k='round'
            if k in ('circle','disc'):
                require(len(pts)==3,'ink: circle center x,y,radius or disc center x,y,diameter')
                x,y,size=[num(v,0,100) for v in pts]
                radius=size if k=='circle' else size/2
                require(radius>0,'empty circle')
                k='ellipse';pts=[max(0,x-radius),max(0,y-radius),min(100,x+radius),min(100,y+radius)]
            if k in ('bar','stroke','polyline'):k='line'
            if k in ('line','polygon'):
                width=None
                if pts and isinstance(pts[0],tuple):
                    if k=='line' and not isinstance(pts[-1],tuple):width=pts.pop()
                    pairs=pts[0] if len(pts)==1 else pts
                    if pairs and isinstance(pairs[0],tuple):
                        require(all(isinstance(v,tuple) and len(v)==2 for v in pairs),'ink: expected (x,y) pairs')
                        pts=[v for pair in pairs for v in pair]
                    else:pts=list(pairs)
                if k=='line' and len(pts)%2 and width is None:width=pts.pop()
                require((6 if k=='polygon' else 4)<=len(pts)<=64 and len(pts)%2==0,
                        'ink '+str(k)+': use x1,y1,x2,y2,... (>=3 pairs for polygon, >=2 for line)')
                if width is not None:pts.append(num(width,.05,100))
            else:
                require(k in ('rect','ellipse','round') and (len(pts)==4 or k=='round' and len(pts)==5),
                        f'ink {name} part {index}: {k} has {len(pts)} args. rect/round: x,y,x2,y2[,radius]; ellipse: x,y,x2,y2')
            out.append([k,color(c),*[num(x,0,100) for x in pts]])
        self.ir['ink'][name]=out
    def node(self,count,name,kind,label,c,*keys):
        require(type(count)==int and 1<=count<=400,'count must be integer 1..400')
        self.total+=count
        require(self.total<=1500 and len(self.names)<150,'scene complexity')
        name=string(name)
        # Assign local indices to repeated, unlinked drawing layers.
        if name in self.names:
            self.ambiguous.add(name)
            name=name+'#'+str(len(self.names))
            require(name not in self.names,'ambiguous layer id')
        self.names.add(name)
        attached=None
        if kind in self.ir['ink']:
            attached=string(label,84) if label not in ('-','') else None
            label,kind=kind,'ink'
        require(kind in SHAPES or kind=='ink','unknown object type '+str(kind)[:30])
        label=string(str(label) if type(label) in (int,float) else (label or "-"),84)
        if kind in ('photo','focus','prism'):
            ref,_,region=label.replace('.img','').partition('@')
            require(ref in self.assets,'unknown asset '+ref)
            label=ref+('@'+region if region else '')
            if region:require(any(r['label']==region for r in self.assets[ref].get('regions',[])),'unknown focus area '+region)
        if kind=='ink':
            require(label in self.ir['ink'],'define ink before use')
            if c=='':c='FFFFFF'
        if kind=='count':
            require(re.fullmatch(r'-?\d{1,6}:-?\d{1,6}',label),'count needs start:end')
        keys=expand(keys);require(2<=len(keys)<=45,'use 2..45 keys')
        self.keycount+=len(keys)*count;require(self.keycount<=12000,'key budget')
        points=[]
        for raw in keys:
            v=list(seq(raw));layout='solo'
            if count==1 and len(v)>4 and v[4]=='':
                # Compact pose (empty layout, roll, depth, yaw) has no opacity slot.
                v=v[:4]+v[5:6]+[1]+v[6:]
            if count>1:
                require(len(v)>=5,'many needs layout')
                layout=v.pop(4)
                require(type(layout)==str and (layout in LAYOUT or re.fullmatch(r'(?:grid|split):[1-9]\d?',layout)),'invalid layout '+str(layout)[:24])
            require(4<=len(v)<=8,'key = (time,x,y,width[,rotation,opacity,depth,yaw])')
            t,x,y,w,*rest=v
            rot,a,z,yaw=rest+[0,1,0,0][len(rest):]
            points.append([self.time(t),num(x,-20000,20000),num(y,-20000,20000),num(w,0,16000),num(rot,-3600,3600),num(a,0,1),num(z,-1200,6000),num(yaw,-85,85),layout])
        if all(p[0]==points[0][0] and p==points[0] for p in points) and self.cuts and points[0][0]==self.end:
            self.ir.setdefault('warnings',[]).append(name+' 仅存在于切镜瞬间，零帧不可见')
            self.names.remove(name)
            return
        require(all(l[0]<r[0] for l,r in zip(points,points[1:])),'times must increase')
        if kind=='mark' and label in self.ir['ink']:kind='ink'
        self.ir['nodes'].append(dict(id=name,kind=kind,label=label,color=color(c),attached=attached,n=count,keys=points))
    def build(self,code):
        require(type(code)==str and len(code)<34000,'source limit')
        try:tree=ast.parse(code)
        except (SyntaxError,RecursionError) as exc:raise ValueError(str(exc)[:170]) from None
        for n in tree.body:
            if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='cut':
                require(n.value.args and isinstance(n.value.args[0],ast.Constant),'cut needs literal seconds')
                t=num(n.value.args[0].value,0,self.d-.01)
                require(t==0 if not self.cuts else t>self.cuts[-1],'cut times must increase from 0')
                self.cuts.append(t)
        for n in tree.body:
            try:self.execute(n)
            except (ValueError,TypeError,ZeroDivisionError,IndexError,OverflowError) as e:raise ValueError(f'line {n.lineno}: {str(e)[:145]}') from None
        valid=self.names|{n['id']+'_'+str(i) for n in self.ir['nodes'] for i in range(n['n'])}
        for a,b,_,s,e,_ in self.ir['links']:require(a in valid and b in valid and e>s and a not in self.ambiguous and b not in self.ambiguous,'broken or ambiguous link')
        for k in ('world','camera'):self.ir[k].sort(key=lambda x:x[0])
        for lens in self.ir.get('lenses',[]):lens.sort(key=lambda v:v[0])
        self.ir['sounds'].sort(key=lambda e:e['time'])
        require(self.ir['nodes'] and self.ir['world'],'stage and objects required')
        require(len(self.ir['sounds'])<=90 and len(self.ir['links'])<=90 and len(self.ir['world'])<=52 and len(self.ir['camera'])<=110,'timeline budget')
        return self.ir
def compile_motion(code,duration,assets=()):
    return Compiler(duration,assets).build(code)


def diagnose(code,duration,assets=()):
    """Best-effort lint pass. No output of this pass is executable or rendered."""
    if len(code)>34000:return []
    try:tree=ast.parse(code)
    except (SyntaxError,RecursionError):return []
    probe=Compiler(duration,assets)
    errors=[]
    for statement in tree.body:
        if isinstance(statement,ast.Expr) and isinstance(statement.value,ast.Call):
            call=statement.value
            if isinstance(call.func,ast.Name) and call.func.id=='cut' and call.args and isinstance(call.args[0],ast.Constant):
                t=call.args[0].value
                if type(t) in (int,float):probe.cuts.append(t)
    for statement in tree.body:
        try:probe.execute(statement)
        except (ValueError,TypeError,ArithmeticError,IndexError,RecursionError) as exc:
            errors.append((statement.lineno,str(exc)[:135]))
            if len(errors)==5 or probe.budget<=0:break
    return errors
