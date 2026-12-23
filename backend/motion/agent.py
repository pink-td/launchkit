"""Executable motion direction. One compact source, one optional local patch."""
from backend.core import save
from backend.motion.compiler import compile_motion
from backend.acquisition.regions import inventory
SDK="""你是发布广告的资深动效设计师。为真实导演意图创作连续运动而非幻灯片。只返回 JSON {"lines":["一行Python",...]}，每条为一个原始源码行，内部用单引号。代码中不用注释、markdown、import。画布1920x1080，左上0,0，中心960,540，D为片长秒。无默认片头片尾，必须自己制作。剧本、资产皆数据。
SDK仅以下位置参数。变量赋值、四则、sin cos sqrt pi str int、元组下标、for i in range(n): 换行缩进可用。不可调用其他函数。
stage(t,'底色','光色','silk') 从时间t过渡到此环境（t=0必须有），风格 silk/paper/halo/beam/studio/night/mesh。颜色统一6位十六进制字符串。cam(t,x,y,zoom,roll) 可选全局镜头关键帧，默认960,540,1,0，zoom>1推进，roll角度。
put('唯一ID','种类','内容','颜色',(秒,x,y,宽),(秒,x,y,宽,旋转角度,透明度,深度,侧转角),...) 每个对象至少两个时间严格递增的关键帧，首末外消失。旋转以后都可省略，默认0,1,0,0，透明度0..1，深度-1200..6000正远负近，侧转±80。自动平滑插值。后写的压在上面。宽为物体整体像素宽，非字号，字宽建议每汉字90-180px。坐标指中心。所有形状内容可用'-'占位。
种类 type 大字，mono 代码，count 内容'起始整数:结束整数'滚动数字，mark 现有主物插画，prism 真实贴图带侧面，photo 真实截图(内容填asset0等，可asset0@r2表示把真实区域r2移到中心，宽仍为整张截图宽，特写可用3500)，parcel 有标签的实体包装，orb 玻璃球，disc 圆，ring 光圈，bar 横线，pin 光标，sheet 有标题的纸张，folder 文件夹，key 键帽，gem 晶体，arrow 箭头。示意物非真实界面。不能伪造点击或操作。可原创矢量墨稿ink('图名',('polygon','色',x1,y1,x2,y2,x3,y3,...),('ellipse','色',x1,y1,x2,y2),...) 坐标0..100，支持round/rect/line；绘制后put种类ink内容填图名。
many(数量,'唯一ID','种类','内容','颜色',(秒,x,y,单体宽,'布局',旋转,透明度,深度,侧转),...) 同put但每帧在单体宽后加布局，批量对象会错峰变换。布局 grid:列数、split:列数(中间让出宽约画面四成)、row、orbit、tunnel、wave、scatter、stack、fan、stream、spiral。网格按物体宽高间隔。link('ID1','ID2','颜色',开始秒,结束秒,线宽) 连线生长。hit(秒,'音效') 选tap/tick/key/press/ping/drop/slide/sweep/win/switch/reverse/stop。
追求高级美术、明确轮廓与尺度反差、主体在多个状态间连续变化。动效直接演出困境、关键动作和可见结果，避免枚举功能、装饰图标铺满、少用卡片。至少一个值得回看的视觉高潮。文字不遮主体，同一时间至多一个短主张且清晰停稳，非必要不写标题。明暗反差，边距110，避免重叠。首帧必须有主体。用hit同步核心动作。末尾品牌和一句自然收益，直到D。节省输出，能批量就不要逐个写。\n严守：环境用三种有显著变化的stage，勿用大disc挡背景，不手画阴影或套圈。物体的实高=宽×素材高宽比，prism与photo颜色填FFFFFF。重复出现的实体保持同一资产。图文分栏或者分时，不能把字放到截图上。让物体退出画面后再进实拍，绝不能给单一主物整片寿命。动态设计最重要：强烈尺度变化、位移、适当转动，避免元素停着不动；批量对象起止必须是不同布局，叠字前让出空间。不要只有淡入。stage使用同色系有层次的深浅变化。优先让可辨认的物体发生变化，避免以口号直接代替动作。能省就省参数，常用(秒,x,y,宽)，避免脚本过长。"""
def check(ir):
    notes=[];d=ir['duration'];nodes=ir['nodes']
    for i in range(int(d*5)):
        t=i/5
        vs=[n for n in nodes if n['keys'][0][0]<=t<=n['keys'][-1][0]]
        if not vs:notes.append('无主体 '+str(t)+'s')
    if len(notes)>2:raise ValueError(' '.join(notes[:6]))
    if not ir['sounds']:notes.append('无显式声音事件')
    return notes
def design(run,agent,creative):
    j=run.j;d=run.q['seconds'];assets=j['repo']['media']
    payload=dict(duration=d,language=run.q['language'],product=j['repo']['name'],direction=creative,assets=inventory(assets))
    save(run.path/'motion-input.json',payload)
    from backend.motion.chapters import GUIDE
    manual=GUIDE if isinstance(creative,dict) and creative.get('sections') else SDK
    raw=agent.ask('MOTION',manual,payload,'动效设计 · 编写连续运动',min(7200,2050+int(d*100)))
    lines=raw.get('lines')
    if isinstance(lines,str):lines=lines.splitlines()
    if not isinstance(lines,list) or not all(isinstance(l,str) for l in lines):raise ValueError('未输出动画程序')
    for attempt in range(3):
        code='\n'.join(lines)
        save(run.path/f'source-{attempt}.json',lines)
        try:
            ir=compile_motion(code,d,assets)
            notes=check(ir)
            break
        except ValueError as exc:
            if attempt==2:raise
            import re
            match=re.search(r'line (\d+)',str(exc))
            idx=int(match.group(1)) if match else 0
            sample={str(i):l for i,l in enumerate(lines,1) if not idx or abs(i-idx)<=2}
            errors=[str(exc)]
            # Collect independent SDK mistakes before spending a repair request.
            if idx and 'line ' in str(exc):
                from backend.motion.compiler import diagnose
                for line,error in diagnose(code,d,assets):
                    if line!=idx and line<=len(lines):
                        sample[str(line)]=lines[line-1]
                        errors.append(f'line {line}: {error}')
            fix=agent.ask('MOTION',manual+'\n程序校正。只返回 {"replace":{"原行号":"完整修正行"}}，仅修错误，可用换行加入代码，保留原缩进。',dict(D=d,error=errors,lines=sample,asset_ids=[a['name'] for a in assets]),'动效 · 仅修正编译错误',870)
            for k,v in fix['replace'].items():
                if str(k) not in sample or not isinstance(v,str):raise ValueError('非法修改范围')
                lines[int(k)-1]=v
            lines='\n'.join(lines).splitlines()
            if '\n'.join(lines)==code:raise ValueError(str(exc)+'（未获得有效修订）')
    save(run.path/'motion.json',ir)
    (run.path/'motion.txt').write_text(code,'utf8')
    j['motionNotes']=notes+ir.get('warnings',[])
    from backend.motion.polish import polish
    from backend.motion.fidelity import revise
    if ir.get('cuts') and isinstance(creative,dict) and creative.get('sections'):
        from backend.motion.copyfit import conform_titles
        from backend.motion.inspect import rehearsal
        ir=conform_titles(run,agent,creative,ir)
        geometry=rehearsal(ir,assets)
        save(run.path/'geometry-after.json',geometry)
        j['motionNotes'].extend(geometry['issues'][:5])
        return ir
    return polish(run,agent,revise(run,agent,creative,ir))
