"""Join an already permitted empty-container route to scoped result evidence.
Browser input remains the original route's own native controls.
"""
from __future__ import annotations

import time

from tools import local_named_collection_action as action,nested_record_proof as proof


class Unverified(ValueError):
    pass


class Flow:
    def __init__(self,intent):
        self.intent=intent
        self.wizard=self.parent=None
        self.rows=[]
        self.control_boxes=[]
        self.before_picture=None

    @staticmethod
    def _bound(page,intent,**kw):
        # Give the real modal's opening transition one bounded window. Every
        # read repeats the unchanged live visibility and ownership checks.
        url=page.url;end=time.monotonic()+.65
        while True:
            if page.url!=url:raise Unverified("nested_record_exact_document_changed")
            try:return action.before(page,intent,**kw)
            except action.Rejected as exc:
                if (exc.code not in ("nested_record_pristine_title_not_verified","nested_record_same_detail_not_verified")
                        or page.url!=url or time.monotonic()+.065>=end):
                    raise Unverified(exc.code) from None
            page.wait_for_timeout(65)

    def step(self,page,index,row,shot=None):
        if index==self.intent["blankIndex"]:
            self.wizard=self._bound(page,self.intent,phase="wizard")
            if self.wizard is None:raise Unverified("named_collection_blank_wizard_unverified")
        if index==self.intent["childFillIndex"]:
            if self.wizard is None:raise Unverified("named_collection_original_wizard_missing")
            self.parent=self._bound(page,self.intent,phase="detail",parent=self.wizard)
            if self.parent is None:raise Unverified("named_collection_created_owner_unverified")
        if index in (self.intent["childFillIndex"],self.intent["commitIndex"]):
            bounds=row.get("box")
            if not isinstance(bounds,(list,tuple)) or len(bounds)!=4:
                raise Unverified("named_collection_local_control_bounds_missing")
            self.control_boxes.append(list(bounds))
        if index==self.intent["commitIndex"]:
            fact=self.observe(page)
            if fact is None or fact.get("count")!=0:
                raise Unverified("named_collection_exact_native_empty_state_unverified")
            self.rows.append(fact)
            if shot is not None:self.before_picture=shot()

    def observe(self,page):
        if self.parent is None:return None
        bound=self._bound(page,self.intent,phase="detail",parent=self.parent)
        if bound is None or bound.facts()!=self.parent.facts():return None
        return proof.inspect(page,self.intent["probe"],bound.proof_scope())

    def view_phase(self,index):
        if index==self.intent["openerIndex"]:return "original-collection-overview"
        if index<=self.intent["blankIndex"]:return "native-new-container-dialog"
        return "verified-new-collection"

    def snapshot(self,page):
        self.rows.append(self.observe(page))

    def output(self,frames,negative):
        if self.parent is None or len(self.rows)!=3:
            raise Unverified("named_collection_proof_phases_missing")
        return dict(recordExecution=dict(protocol=proof.SCOPE,control=negative,
                    **self.parent.facts(),controlBoxes=self.control_boxes),
                    recordObservations=list(self.rows),
                    **({"surfaceFrames":[self.before_picture,frames[-2],frames[-1]]}
                       if self.before_picture is not None and len(frames)>=2 else {}))

    def retained(self,page,monitor,observed):
        if self.parent is None or len(self.rows)!=3:return None
        # Only the host-owned frozen document reload can cross the navigation
        # boundary. Start the no-submission witness *after* that reload.
        page._studio_check_retained_state()
        stop=monitor(page,True)
        requested=[]
        def track(req):
            if req.resource_type in ("document","xhr","fetch","websocket") or req.method not in ("GET","HEAD"):
                requested[:]=[True]
        page.on("request",track)
        fact=None
        try:
            try:live=action.reopen(page,self.parent,lambda:not requested)
            except action.Rejected as exc:raise Unverified(exc.code) from None
            if live is not None:
                observed(page)
                fact=proof.inspect(page,self.intent["probe"],live.proof_scope())
        finally:
            page.remove_listener("request",track)
            network=stop()
        if network or requested:raise Unverified("named_collection_reopen_attempted_service_or_navigation")
        return fact


def start(plan):
    candidate=action.intent(plan)
    return Flow(candidate) if candidate is not None else None


def verify(negative,one,two,plan):
    intent=action.intent(plan)
    if intent is None:return None,0
    runs=(negative,one,two)
    executions=[r.get("recordExecution") for r in runs]
    if not all(isinstance(x,dict) and x.get("protocol")==proof.SCOPE and x.get("control") is (i==0)
               for i,x in enumerate(executions)):
        return None,0
    keys=("ownerKey","titleHash","controlBoxes")
    base=executions[0]
    if any(any(x.get(key)!=base.get(key) for key in keys) for x in executions[1:]):return None,0
    return proof.verify(*runs,dict(ownerKey=base["ownerKey"],titleHash=base["titleHash"],
                                   controlBoxes=base["controlBoxes"],probe=intent["probe"]))
