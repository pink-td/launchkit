from unittest import TestCase
from tools import narrative_capture as N,offline_trial as G


def control(index, tag, ty, name, scope="", **more):
    return {"i":index,"id":"control-"+str(index),"tag":tag,"type":ty,"label":name,
            "scopeKey":scope,"hint":"","value":"","form":False,"opts":[],**more}


class ScopedWorkflowPlans(TestCase):
    def test_two_local_fields_right_action_and_cross_panel_veto(self):
        a=control(1,"input","number","Width","cluster:0/1",min="0",max="99")
        b=control(2,"input","number","Height","cluster:0/1",min="0",max="99")
        filter_button=control(3,"button","button","Apply","region:0/2")
        toolbar=control(4,"input","search","Filter results","region:0/3")
        apply=control(5,"button","button","Apply dimensions","cluster:0/1")
        groups=G.plans([toolbar,a,b,filter_button,apply])
        sensible=[p for p in groups if len(p)>=2]
        self.assertTrue(sensible)
        self.assertEqual([s["row"]["i"] for s in sensible[0]],[1,2,5])
        self.assertEqual({s["workflowScope"] for s in sensible[0]},{"cluster:0/1"})
        self.assertTrue(all({s["row"]["i"] for s in p}<={1,2,5} for p in sensible))
        self.assertIn(3,[p[0]["row"]["i"] for p in groups if len(p)==1])
        specs=G.label_rows(sensible[0])
        self.assertEqual(N.checked_specs(specs),specs)
        with self.assertRaisesRegex(N.Stop,"scope_not_bound_to_all_steps"):
            N.checked_specs([dict(specs[0],workflowScope="region:9"),*specs[1:]])

    def test_same_input_enter_remains_possible_without_group(self):
        text=control(1,"input","text","Type a task and press Enter")
        plans=G.plans([text])
        self.assertIn(["fill","enter"],[[s["op"] for s in p] for p in plans])

    def test_two_list_boxes_and_local_value_not_an_unrelated_numeric_widget(self):
        choices=[]
        for group,name in enumerate(("Input unit","Output unit")):
            for i,s in enumerate(("Aster","Birch","Cedar")):
                choices.append(control(1+group*3+i,"div","",""+s,"choice:0/2",
                              choiceGroup=group,choiceLabel=name,choiceActive=i==0))
        wrong=control(51,"input","number","Display width","cluster:0/8",min="1",max="99")
        right=control(52,"input","number","Input amount","choice:0/2",min="1",max="99")
        seq=[p for p in G.plans([wrong,*choices,right]) if p[0]["op"]=="choose"]
        self.assertEqual(len(seq),1)
        self.assertEqual(seq[0][1]["row"]["i"],52)
        self.assertEqual(seq[0][1]["workflowScope"],"choice:0/2")
        self.assertFalse(any(p[0]["op"]=="choose" for p in G.plans([wrong,*choices,dict(right,scopeKey="")])))
