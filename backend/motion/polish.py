from backend.motion.inspect import rehearsal
from backend.core import save
from backend.motion.agent import check
from backend.motion.compiler import num,color
from copy import deepcopy
GUIDE="""动效预演，调整构图解决长时间遮挡。返回 JSON {"patch":[["id",dx,dy,缩放倍数,"新颜色或-"]],"remove":["删除非必要装饰id"]}。只列问题对象，同一ID仅一次。偏移单位像素，(0,0)在左上，缩放只改宽高，倍数0.2-1.5。画面1920x1080。objects=[id,类型,内容,颜色,数量,开始秒,结束秒,峰值中心x,y,宽,高,布局]。切勿删除主体、文字、批量对象、截图。文字出界时移动回安全区。背景上的字需高对比。disc是不透明圆，不能做阴影。保留有意的短转场。"""
def apply_patch(ir,fix):
    result=deepcopy(ir);objs={n['id']:n for n in result['nodes']}
    for key in fix.get('remove',[]):
        if key in objs and objs[key]['kind'] in ('bar','ring','disc') and objs[key]['n']==1:
            if not any(key in link[:2] for link in ir['links']):del objs[key]
    seen=set()
    for key,dx,dy,ratio,c in fix.get('patch',[]):
        if key not in objs or key in seen:continue
        seen.add(key);node=objs[key]
        if c!='-':node['color']=color(c)
        for v in node['keys']:
            v[1]+=num(dx,-1600,1600);v[2]+=num(dy,-900,900);v[3]*=num(ratio,.2,1.5)
    result['nodes']=list(objs.values())
    return result
def polish(run,agent,ir):
    assets=run.j['repo']['media'];diag=rehearsal(ir,assets)
    save(run.path/'geometry-before.json',diag)
    if not diag['issues']:return ir
    req=dict(duration=ir['duration'],background=ir['world'],**diag)
    fix=agent.ask('MOTION',GUIDE,req,'动效 · 几何预演及局部修订',650)
    try:
        result=apply_patch(ir,fix)
        check(result);after=rehearsal(result,assets)
        save(run.path/'geometry-after.json',after)
        if len(after['issues'])>=len(diag['issues']):raise ValueError('未减少遮挡')
        save(run.path/'patch.json',fix);save(run.path/'motion.json',result)
        run.j['motionNotes']+=after['issues'][:4]
        return result
    except (TypeError,KeyError,ValueError,AttributeError) as exc:
        run.j['motionNotes']+=['几何修订未采用 '+str(exc)[:90]]+diag['issues'][:3]
        return ir

