from team import *
from campaign_film import api
BASE=Path(__file__).parent
async def cut(t,plan,D,unit):
 f=t.path
 path=f/'cut.json'
 if not path.exists():
    prompt="""作为动效导演重剪完整广告，读取 product(ctx,p) 的真实进度、鼠标位置和内容。输出纯JSON：
{"hook":"用中文6-10字说出用户原先的具体困境或吸引人的动作","win":"6-12个汉字说出具体做了什么带来什么效果","tag":"一句直接说明产品用途的中文短句，8-15字","brand":"正确的正式产品名字","bpm":105,"colors":["#5011cc","#0987ed","#db85ed"],"hits":[2.5,6.7,11.1],"keys":[[0,0,640,360,1.0],[0.5,0.45,640,360,1.3],[1,0.95,640,360,1.0]]}
keys为产品演示期间的时间比例0-1、产品内部进度p、原始焦点x,y、镜头倍率。至少10个精细关键帧，首尾时间必须0和1，时间严格上升，保证流畅加速减速、特写和全景交替并跟随主体，至少两次1.6倍以上明确特写。不要用示例值照抄！先读实现再设计，使得从未用过产品的观众看懂具体用法。不要进入product内部自带的落版、消失或空屏阶段。在有意义的收获处结束，最后倍率1。品牌广告的环境色请从产品本身取灵感，选择明快有质感的三个不同颜色，和界面有对比。总时长秒数为"""+str(D)+"""，产品演示为全片12%-84%，hits以全片秒为单位按真实动作选择3到7个。BPM按情绪选择85-145。不要解释。"""
    raw=await t.ask('motion',prompt+J(plan)+unit,'director',turns=1)
    v=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
    assert len(v['keys'])>=3
    t.store('cut.json',J(v))
 v=json.loads(path.read_text('utf8'))
 check=f/'review.json'
 if not check.exists():
    facts=(f/'facts.md').read_text('utf8')
    raw=await t.ask('review','审核落版与主创文案，去掉所有虚构障碍、未经证实的性能数字、夸张、杜撰承诺。开场用强烈精炼的正面动作或用户需求，不能捏造产品bug。收获句突出实际成果，用中文，结尾准确说明产品用途。必须核对产品名与README定位，不把边缘特性当产品。只返回JSON {"hook":"不超过9字","win":"不超过13字","tag":"不超过16字","brand":"正式产品名"}。'+facts+J(v)+unit[:1200],'director',turns=1)
    data=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
    t.store('review.json',J(data))
 v.update({k:str(w) for k,w in json.loads(check.read_text('utf8')).items() if k in ['hook','win','tag','brand']})
 from polish import polish
 v["duration"]=D
 art=await polish(t,v,unit)
 v.update(art)
 v['hits']=v.get('beats') or v['hits']
 edit=(BASE/'cut.js').read_text('utf8').replace('/*PLAN*/',J(v))
 t.store('master.js',edit)
 from export import produce
 await produce(t,v,D,unit,edit)
