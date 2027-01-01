from unittest import TestCase
from paged_review import audit


def sample(error=False):
    events=[]
    views=[]
    rows=[]
    def view(value=None,failure=""):
        nodes=[["BUTTON","Save",80,120,50,20]]
        if value:
            nodes.extend([["DIV","7",20,20,18,10],["DIV",value,80,20,60,10],
                          ["DIV","9",20,40,18,10],["DIV","stable",80,40,60,10]])
        return dict(text=failure,url="local",nodes=nodes)
    views.append(view())
    def step(op="click",path=None,items=None,page="1",search="",value=None,text=""):
        events.append(dict(time=len(events)+1,input=dict(op=op,text=text,x=80,y=120)))
        if path:
            rows.append(dict(ts=len(events)+.2,method="GET",path=path,status=200,
                             result=items,query=dict(p=page,q=search)))
        views.append(view(value))
    def listing(value,page="1",query=""):
        step(path="rows",items=[dict(id=7,name=value),dict(id=9,name="stable")],
             page=page,search=query,value=value)
    def detail(name):
        step(path="detail",items=dict(id=7,name=name))
    step(path="rows",items=[])
    listing("old","2")
    listing("old",query="old")
    detail("old")
    step("fill",text="new")
    if not error:
        views[-1]["nodes"][0][1]="Cancel"
        step()
        listing("old",query="old")
        detail("old")
        step("fill",text="new")
    step()
    rows.append(dict(ts=len(events)+.2,path="save",method="PATCH",status=200,
                     body=dict(id=7,name="new"),result=dict(success=not error,msg="invalid")))
    if error:
        views[-1]["text"]="invalid"
        step("reload",path="detail",items=dict(id=7,name="old"))
    else:
        step("reload")
        listing("new","2")
        listing("new",query="new")
        detail("new")
    return dict(views=views,requests=rows),dict(events=events,start=0,end=len(events)+1)


def verify(e,t,error=False):
    return audit(e,t,key="id",identity=7,control=9,field="name",listing="rows",
                 detail="detail",write="save",page="p",search="q",rejected=error)


class Pagination(TestCase):
    def test_large_view_preserves_bottom_controls(self):
        import ast,subprocess
        from pathlib import Path
        tree=ast.parse(Path(__file__).with_name("reel.py").read_text("utf8"))
        script=next(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and
                    isinstance(n.value,str) and "rows.length<=320" in n.value)
        subprocess.run(["node","-"],input="""
const assert=require("node:assert/strict");
for(const count of [140,190,320,420]){
 const document={querySelectorAll:()=>Array.from({length:count},(_,i)=>({
   tagName:"BUTTON",innerText:String(i),getBoundingClientRect:()=>({left:0,top:200,width:15,height:15})
 }))};
 const rows="""+script+""";
 assert.equal(rows.length,Math.min(320,count));
 assert.equal(rows[0][1],"0");
 assert.equal(rows.at(-1)[1],String(count-1));
}
""", text=True,check=True)

    def test_page_filter_and_fresh_detail(self):
        self.assertEqual(verify(*sample())["entity"],7)
        for edit in (
            lambda e,t:e["requests"][1]["query"].update(p="1"),
            lambda e,t:e["requests"][-1]["result"].update(id=8),
            lambda e,t:e["requests"][-3]["result"][1].update(name="changed"),
            lambda e,t:e["views"][5]["nodes"][0].__setitem__(1,"Submit"),
            lambda e,t:e["requests"][-2]["query"].update(q=""),
            lambda e,t:e["views"][-2]["nodes"][2].__setitem__(1,"wrong"),
            lambda e,t:e["requests"].insert(7,e["requests"][6])
        ):
            e,t=sample()
            edit(e,t)
            with self.assertRaises(ValueError):
                verify(e,t)

    def test_failure_is_visible_and_state_unchanged(self):
        self.assertEqual(verify(*sample(True),True)["retained"],"old")
        for edit in (
            lambda e,t:e["views"][-2].update(text="invalid 保存成功"),
            lambda e,t:e["views"][-2].update(text=""),
            lambda e,t:e["requests"][-1]["result"].update(name="new"),
            lambda e,t:e["requests"][-2]["result"].update(success=True),
            lambda e,t:t["events"][-1]["input"].update(op="wait")
        ):
            e,t=sample(True)
            edit(e,t)
            with self.assertRaises(ValueError):
                verify(e,t,True)
