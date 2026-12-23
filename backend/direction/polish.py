"""Local editorial continuity pass. Keep the director's choice of viewpoint and rhythm."""
def finish(run,agent):
    from backend.direction.editor import editorial
    editorial(run,agent)
    plan=run.j['plan'];shots=plan['shots'];notes=[]
    for i,s in enumerate(shots):
        if i and s['items']==shots[i-1]['items'] and shots[i-1]['visual']==s['visual']:
            plan['issues'].append('连续镜头没有展示新的变化，请复核')
        if s['transition']=='match' and i+1<len(shots):
            common=next((x for x in s['items'] if x in shots[i+1]['items'] and len(x)<=24),'')
            if s['anchor'] and s['anchor']==shots[i+1]['anchor']:continue
            if common:s['anchor']=shots[i+1]['anchor']=common
            else:s['transition']='dissolve';notes.append('没有共同对象的匹配剪辑改为叠化')
    plan['notes']=notes
    return plan
