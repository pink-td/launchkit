from unittest import TestCase
from copy import deepcopy

from plates import require_identity,layer_options


class LayerIdentity(TestCase):
    def test_changed_parent_crop_transform_or_ambiguous_anchor(self):
        subject=dict(identity="field",group=["form"],clip=[0,0,200,80],
                     box=[24,12,180,48],transforms=["none"])
        front=dict(identity="tooltip",group=["portal"])
        state=dict(identities=[subject,front])
        meta=dict(semantic=subject,front=front)
        require_identity(meta,state,deepcopy(state))
        for field,value in [("group",["other"]),("clip",[0,0,80,80]),
                            ("transforms",["translate(10px)"]),("identity","new")]:
            changed=deepcopy(state)
            changed["identities"][0][field]=value
            with self.assertRaises(ValueError):
                require_identity(meta,state,changed)
        for rows in [[subject],[subject,front,front],[]]:
            with self.assertRaises(ValueError):
                require_identity(meta,state,dict(identities=rows))

    def test_occlusion_never_authorizes_independent_motion(self):
        obj=dict(id="anchor-1-0",event=1,foreground="cover")
        options=layer_options([dict(event=1,kind="target")],
                             dict(objects=[obj],source="raw"),dict(raw="raw"),
                             [dict(id=1,at=1,until=3)],{1})
        self.assertEqual(options[0]["level"],"recorded")
