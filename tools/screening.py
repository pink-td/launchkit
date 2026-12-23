"""Summarize actual media sources and cut lengths from the final timeline."""
from pathlib import Path
import sys
from studio_trial import LIB,load,verify

def summary(job):
    if not job.isalnum(): raise ValueError('Invalid job')
    verify(job)
    folder=LIB/job
    work=load(folder/'job.json')
    qa=load(folder/'quality.json')
    cut=work['finalPlan']
    images={x['name'].split('.')[0]:x for x in work['repo']['media']}
    modes=dict()
    rows=[]
    for k,(shot,r) in enumerate(zip(cut['shots'],cut['studio']['scenes'])):
        op=r['op']
        origin={'input':'输入示例','canvas':'分层插画','scan':'原图运镜','gallery':'原图组接','seal':'落版','kinetic':'排字','rewrite':'输入输出示例',
                'strike':'按键示意','sculpt':'物件','trace':'路径动画'}.get(op,op)
        if op=='scan' and images[r['a']].get('footage'):origin='仓库动态图'
        modes[origin]=modes.get(origin,0)+shot['end']-shot['start']
        items=[r['a'],r['b'],r['caption']]
        if op in ('scan','gallery'):items=[images[v]['path'] for v in r['a'].split('|')]
        if op=='canvas':items=['插画物件 × '+str(len(r.get('cast',[])))]
        if op=='sculpt' and r['object']!='keycap' and (r['b'] or len(r['a'])>7):items=items[1:]
        if op=='strike' and r['a'].lower()==r['b'].lower():items=items[:1]
        shown=' · '.join(x for x in items if x).replace('|','\\|')
        rows.append(f"| {k+1} | {shot['start']:.2f}–{shot['end']:.2f} | {origin} | {shown} |")
    calls=work['calls']
    path=work['request']['repo']
    header=[
        '# '+path,
        f"[打开成片](film.mp4) · [分镜预览](proof.jpg) · [公开仓库](https://github.com/{path})",
        f"后端版本 `{load(folder/'run.json')['engine'][:12]}`　时长 {qa['seconds']:.1f} 秒　{qa['frames']} 帧　配乐 {cut['soundtrack']}",
        f"模型请求 {len(calls)} 次，其中 {sum(c['cached'] for c in calls)} 次复用。服务报告用量 {sum(c['tokens'] for c in calls):,} tokens。",
        '按每镜的主要画面统计。过渡镜头计在原时间段，截图内的界面文字与额外排字分开计算。',
        '　'.join(f'{k} {v:.1f} 秒' for k,v in modes.items()),
        '| 镜头 | 秒 | 来源 | 素材或编排内容 |\n|---|---|---|---|\n'+'\n'.join(rows),
        '截图中的运动来自摄影机，示例和插画由程序绘制。未运行用户仓库。技术检查不代表经过事实或审美验收。'
    ]
    (folder/'审片记录.md').write_text('\n\n'.join(header),'utf-8')
    print(path,header[5],qa['concerns'],flush=True)
if __name__=='__main__':
    for item in sys.argv[1:]:summary(item)
