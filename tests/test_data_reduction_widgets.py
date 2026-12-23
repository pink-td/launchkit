import copy
from unittest import TestCase

from tools import data_reduction_widgets as D


class Page:
    url = "https://preview.invalid/index.html"
    def __init__(self,data):
        self.data=data
    def evaluate(self,_js):
        return self.data


class ReadoutTest(TestCase):
    def test_only_authorized_column_values(self):
        def cell(x,i,j):
            return dict(value=x,box=[100+100*i,120+30*j,100,30],textBox=[105+100*i,125+30*j,28,13])
        data=[("Amber","North","Ready"),("Birch","East","Hold"),("Cedar","West","Ready"),("Dune","North","Hold")]
        rows=[dict(key=f"dom:0/1/{j}",box=[100,120+30*j,300,30],
                   cells=[cell(x,i,j) for i,x in enumerate(line)]) for j,line in enumerate(data+[data[0]],1)]
        record=dict(kind=D.TAG,key="id:result",stamp=123,box=[100,120,300,180],
                    headers=[cell(v,i,0) for i,v in enumerate(("Item","Team","Status"))],rows=rows)
        self.assertEqual(len(D.observe(Page([record]))[0]["rows"]),5)
        self.assertEqual(D.observe(Page([record,record])),[])
        changed=copy.deepcopy(record)
        changed["rows"][0]["cells"][1]["value"]="Unexpected"
        self.assertEqual(D.observe(Page([changed])),[])
        changed=copy.deepcopy(record)
        changed["rows"][4]["cells"][1]["value"]="West"
        self.assertEqual(D.observe(Page([changed])),[])
        self.assertEqual(D.observe(Page([record]))[0]["headers"][0]["textBox"],[105,125,28,13])
        record["headers"][0]["textBox"]=[99,125,4,13]
        self.assertEqual(D.observe(Page([record])),[])
