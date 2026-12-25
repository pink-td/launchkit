"""Desktop front door for the existing local, no-listener repository CLI."""
from __future__ import annotations

import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import sys
from threading import Thread
import tkinter as tk
from tkinter import filedialog,ttk

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from tools.desktop_repository_runner import RunnerRejected, inspect_resume, output_path, resume_run, run, validated_inputs

STAGES={
    "pin":"锁定提交","download":"获取归档","research":"读取资料","build":"检查构建",
    "startup":"入口与页面","action":"查找并执行原生操作","result":"独立复验结果",
    "capture":"录制连续操作","director":"选镜","edit":"编码","screening":"核验成片",
    "delivery":"交付","release":"检查作者发布包",
}
STATES={"registered":"已登记","working":"正在处理","failed":"未通过","partial":"部分证据",
        "candidate":"技术检查通过","author_candidate":"作者工件候选","not-started":"未启动",
        "interrupted":"已中断","staged":"母版尚未归档"}
REASONS={
    "local_finish_using_existing_native_recording":"核对原录像后剪辑，不重新打开仓库",
    "local_finish_candidate_original_receipt_unchanged":"独立候选已生成，原失败记录保持不变",
    "local_finish_complete_source_required":"无法核实整条原始录像与正反证据，未生成替代影片",
    "local_finish_original_evidence_changed":"原收据或录像在检查时有变化，本次未交付",
    "local_finish_render_not_verified":"录制证据已保留，这次只重做的剪辑没有通过技术核验",
    "no_supported_safe_native_action":"没有找到可安全操作、可复验的核心控件",
    "no_repeatable_visible_business_result":"已经尝试候选操作，但未复验到真实业务结果",
    "no_second_linked_replay_verified_result":"首个状态有证据，尚未验证下一相连状态",
    "project_requires_isolated_service":"这个项目需后端服务，当前没有可验证的隔离启动方案",
    "verified_isolated_runner_unavailable":"没有可验证的全栈隔离运行器",
    "archive_exceeds_12_mib_budget":"固定提交的源码归档超过下载预算",
    "unbuilt_or_missing_script":"没有可直接使用的浏览器构建文件",
    "public_branch_not_found":"指定的公开分支不存在",
    "local_workbench_is_busy":"旧工作台还有任务在运行，请等它完成",
    "another_command_owns_the_local_diagnosis_lock":"已经有另一个本机制作任务在运行",
    "restore_the_approved_copy_local_runtime":"这个副本缺少本机运行组件",
    "invalid_public_repository_url":"请输入 GitHub 公开仓库首页或固定提交地址",
    "expected_canonical_public_github_url":"请粘贴 GitHub 仓库地址，不带跟踪参数",
    "invalid_public_branch_name":"分支名格式无效；也可留空走默认分支",
    "temporary_master_verified_not_archived":"已通过编码核对，母版仍未归档",
    "native_candidate_passed_technical_checks":"编码后的原生结果区域通过技术核对",
}
KINDS={
    "native-candidate":"实机候选片已生成。画面技术检查通过，仍需人工审片。",
    "author-artifact-candidate":"保留了作者发布包的实拍候选。原源码构建仍未通过。",
    "partial-native-stills":"保留了可复验的原生前后静帧。未验证完整操作流程。",
    "documentary-candidate":"已有授权素材的资料片。没有把它当作实机拍摄。",
    "licensed-documentation-still":"保留了一张授权素材，未生成影片。",
    "no-film":"未生成影片。请看下方阻断和已保留的证据。",
}
SAFE_CODE=re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,115}\Z")
HEX64=re.compile(r"[a-f0-9]{64}\Z")
HEX40=re.compile(r"[a-f0-9]{40}\Z")
RESUME_NAMES={"private-evidence-finish":"用已有原录像生成独立的本机候选，未改原失败记录","same-source-download":"重新获取固定提交","same-snapshot-new-check":"用当前版本重查同一归档",
              "same-snapshot-after-interruption":"从已中断的阶段重查同一归档",
              "reuse-evidence-capture":"保留已验证动作，补采缺失镜头","reuse-evidence-finish":"沿用已有证据，继续制作或归档"}
RESUME_SETUP_ERRORS={"local_resume_receipt_unverified":"找不到可核验的本机原始记录",
                     "local_resume_receipt_changed":"记录已变化，请重新载入",
                     "local_resume_cached_snapshot_mismatch":"同提交的本地压缩包缺失或校验不符，当前记录未改动",
                     "local_resume_archive_reference_unverified":"归档不是已核验的固定压缩包",
                     "local_resume_evidence_unavailable_in_copy":"现有证据不在可续做的副本目录",
                     "local_resume_use_running_workbench":"工作台已在线；请在工作台继续已有证据，不从两个入口同时续做",
                     "local_resume_checkpoint_not_yet_clear":"上次运行待确认，暂不重复运行",
                     "local_resume_safety_boundary_unchanged":"当前隔离仍不支持，不会重复尝试",
                     "local_resume_no_recoverable_stage":"这条失败没有可安全继续的阶段",
                     "local_resume_requires_fixed_public_commit":"没有可核验的公开固定提交",
                     "local_resume_capture_retries_exhausted":"已用完两次补采机会"}


def readable_reason(code):
    if not isinstance(code,str) or not SAFE_CODE.fullmatch(code):
        return ""
    return REASONS.get(code,RESUME_SETUP_ERRORS.get(code,code))


def fixed_source_summary(doc):
    auto=doc.get("automaticRecovery") or {}
    brief=auto.get("sourceBrief")
    if not isinstance(brief,dict) or brief.get("schema")!="studio/source-recovery-brief/v1":
        return []
    if (any(brief.get(k)!=doc.get(k) for k in ("repo","revision","stage","reason")) or
        brief.get("diagnosis")!=doc.get("id") or any(brief.get(k) is not False
          for k in ("filmPass","nativeResultVerified","releaseApproved"))):
        return []
    repo,revision=doc.get("repo"),doc.get("revision")
    if not isinstance(repo,str) or not re.fullmatch(r"[A-Za-z0-9-]{1,100}/[A-Za-z0-9_.-]{1,100}",repo) or ".." in repo:
        return []
    if not isinstance(revision,str) or not HEX40.fullmatch(revision):
        return []
    tree=f"https://github.com/{repo}/tree/{revision}"
    if brief.get("sourceUrl")!=tree:return []
    coverage=brief.get("archiveCoverage")
    if coverage=="verified-archive":
        a=brief.get("archiveSha256")
        if not isinstance(a,str) or not HEX64.fullmatch(a) or a!=doc.get("archiveSha256"):
            return []
    elif coverage not in ("pinned-source-only","archive-unverified") or brief.get("archiveSha256") is not None or brief.get("sources"):
        return []
    header="资料摘要（未生成影片）" if coverage=="verified-archive" else "固定源码（未取得可核验归档）"
    lines=[header,tree]
    paths=brief.get("sources")
    if not isinstance(paths,list) or len(paths)>12:return []
    for item in paths:
        if not isinstance(item,dict):continue
        name=item.get("member")
        if (not isinstance(name,str) or len(name)>160 or
            not all(p and re.fullmatch(r"(?:[A-Za-z0-9][A-Za-z0-9_.-]{0,110}|\.github)",p)
                    for p in name.split("/"))):continue
        expected=f"https://github.com/{repo}/blob/{revision}/{name}"
        if item.get("url")==expected:lines.append(expected)
    return lines

class RepositoryDesktop:
    def __init__(self,window,*,runner=run,resumer=resume_run,reader=inspect_resume):
        self.window=window
        self.runner=runner
        self.resumer=resumer
        self.reader=reader
        self.saved_plan=None
        self.previous_result=None
        self.events=Queue()
        self.running=False
        self.final=None
        self.last_error=None
        self.order={}
        self.url=tk.StringVar(window)
        self.branch=tk.StringVar(window)
        self.status=tk.StringVar(window,"输入公开 GitHub 链接。不需要打开第二个工作台。")
        window.title("LaunchKit 本机验收")
        window.geometry("850x680")
        window.minsize(680,570)
        window.protocol("WM_DELETE_WINDOW",self.close)
        body=ttk.Frame(window,padding=18)
        body.pack(fill="both",expand=True)
        body.columnconfigure(1,weight=1)
        body.rowconfigure(5,weight=2)
        body.rowconfigure(7,weight=1)
        ttk.Label(body,text="从 GitHub 链接制作候选片",font=("Microsoft YaHei UI",16,"bold")).grid(row=0,column=0,columnspan=3,sticky="w")
        ttk.Label(body,text="公开仓库").grid(row=1,column=0,sticky="w",pady=(16,6))
        self.input=ttk.Entry(body,textvariable=self.url)
        self.input.grid(row=1,column=1,columnspan=2,sticky="ew",padx=(12,0),pady=(16,6))
        ttk.Label(body,text="分支（可选）").grid(row=2,column=0,sticky="w")
        self.branch_input=ttk.Entry(body,textvariable=self.branch)
        self.branch_input.grid(row=2,column=1,sticky="ew",padx=(12,8))
        self.button=ttk.Button(body,text="开始验收",command=self.submit)
        self.button.grid(row=2,column=2,sticky="e")
        self.input.bind("<Return>",lambda _:self.submit())
        self.branch_input.bind("<Return>",lambda _:self.submit())
        ttk.Label(body,textvariable=self.status,wraplength=750).grid(row=3,column=0,columnspan=3,sticky="ew",pady=(12,2))
        ttk.Label(body,text="阶段记录（仅列本次实际报告的状态）").grid(row=4,column=0,columnspan=3,sticky="w",pady=(6,2))
        holder=ttk.Frame(body)
        holder.grid(row=5,column=0,columnspan=3,sticky="nsew")
        holder.rowconfigure(0,weight=1)
        holder.columnconfigure(0,weight=1)
        self.ledger=ttk.Treeview(holder,columns=("phase","status","detail"),height=10,show="headings",selectmode="none")
        for key,title,w,stretch in (("phase","阶段",156,False),("status","状态",95,False),("detail","实际结果",500,True)):
            self.ledger.heading(key,text=title)
            self.ledger.column(key,width=w,stretch=stretch,anchor="w")
        self.ledger.grid(row=0,column=0,sticky="nsew")
        ys=ttk.Scrollbar(holder,orient="vertical",command=self.ledger.yview)
        ys.grid(row=0,column=1,sticky="ns")
        self.ledger.configure(yscrollcommand=ys.set)
        ttk.Label(body,text="结果及可核验出处").grid(row=6,column=0,columnspan=3,sticky="w",pady=(12,3))
        self.result=tk.Text(body,wrap="word",height=8,relief="solid",borderwidth=1)
        result_scroll=ttk.Scrollbar(body,orient="vertical",command=self.result.yview)
        self.result.configure(yscrollcommand=result_scroll.set,state="disabled")
        self.result.grid(row=7,column=0,columnspan=3,sticky="nsew",padx=(0,14))
        result_scroll.grid(row=7,column=2,sticky="nse")
        actions=ttk.Frame(body)
        actions.grid(row=8,column=0,columnspan=3,sticky="e",pady=(10,0))
        self.load=ttk.Button(actions,text="载入本机记录",command=self.load_receipt)
        self.load.pack(side="left",padx=(0,8))
        self.prepare_handoff=ttk.Button(actions,text="生成源码交接单",command=self.show_runtime_handoff)
        self.prepare_handoff.pack(side="left",padx=(0,8))
        self.resume=ttk.Button(actions,text="继续同一提交",command=self.resume_current,state="disabled")
        self.resume.pack(side="left",padx=(0,8))
        self.copy=ttk.Button(actions,text="复制结果",command=self.copy_result,state="disabled")
        self.copy.pack(side="left",padx=(0,8))
        self.reveal=ttk.Button(actions,text="打开证据文件夹",command=self.open_evidence,state="disabled")
        self.reveal.pack(side="left")
        self.input.focus_set()
        window.after(100,self.poll)

    def set_result(self,text):
        self.result.configure(state="normal")
        self.result.delete("1.0","end")
        self.result.insert("1.0",text)
        self.result.configure(state="disabled")

    def submit(self):
        if self.running:return
        try:
            url,branch=validated_inputs(self.url.get(),self.branch.get())
        except RunnerRejected as exc:
            self.status.set("未启动。"+(readable_reason(exc.code) or "请检查仓库链接或分支。"))
            self.last_error=exc.code
            return
        self.saved_plan=None
        self.previous_result=None
        self._start(lambda progress:self.runner(url,branch,progress))

    def load_receipt(self):
        if self.running:return
        base=ROOT/"workbench"/"diagnoses"
        chosen=filedialog.askopenfilename(parent=self.window,initialdir=base,title="选择已保存的本机判断记录",filetypes=(("判断记录","diag-*.json"),))
        if not chosen:return
        p=Path(chosen)
        if p.parent!=base or not re.fullmatch(r"diag-[a-f0-9]{18}\.json",p.name) or output_path(f"workbench/diagnoses/{p.name}","receipt")!=p:
            self.status.set("只可载入该副本的本机判断记录。")
            return
        try:plan,doc=self.reader(p.stem)
        except RunnerRejected as exc:
            self.status.set(readable_reason(exc.code));return
        self.order.clear()
        self.ledger.delete(*self.ledger.get_children())
        self.url.set(f"https://github.com/{plan.source.repo}/commit/{plan.source.revision}")
        self.branch.set("")
        self.finish(doc,already_checked=plan)

    def show_runtime_handoff(self):
        if self.running:return
        from tools.isolated_runtime_handoff import Rejected,prepare_saved
        base=ROOT/"workbench"/"diagnoses"
        chosen=filedialog.askopenfilename(parent=self.window,initialdir=base,title="选择已有失败记录，不会重跑",
                                          filetypes=(("本地诊断记录","diag-*.json"),))
        if not chosen:return
        p=Path(chosen)
        if p.parent!=base or output_path(f"workbench/diagnoses/{p.name}","receipt")!=p:
            self.status.set("只能选择当前副本保存的诊断记录。")
            return
        try: document=prepare_saved(p.stem)
        except Rejected as exc:
            message={
                "runtime_handoff_requires_pinned_public_source":"这条记录没有核实过的固定公开源码，不能交接。",
                "runtime_handoff_copy_source_missing_or_unsafe":"这个副本里没有可以核对的原压缩包。",
                "runtime_handoff_no_nonstatic_candidate":"没发现可交给独立机器的启动线索。",
                "runtime_handoff_prior_interaction_failure_not_runtime":"当时页面已打开，卡的是操作；换运行环境不能证明修好。",
                "runtime_handoff_receipt_changed":"原记录正在变化，请等当前任务结束后再选。",
            }.get(exc.code,"记录与固定源码未能对应，不能生成交接单。")
            self.status.set(message)
            return
        popup=tk.Toplevel(self.window)
        popup.title("固定源码交接单")
        popup.geometry("700x480")
        ttk.Label(popup,text="源码已核对，等待独立机器。没有启动应用或生成影片。",padding=12).pack(anchor="w")
        display=tk.Text(popup,wrap="word",height=14)
        body=json.dumps(document,ensure_ascii=False,indent=2)
        display.insert("1.0",body)
        display.configure(state="disabled")
        display.pack(fill="both",expand=True,padx=12)
        def copy():
            popup.clipboard_clear()
            popup.clipboard_append(body)
            self.status.set("已复制固定源码交接单，尚未启动应用。")
        ttk.Button(popup,text="复制交接单",command=copy).pack(anchor="e",padx=12,pady=10)
        self.status.set("已核对源码，未启动应用。")

    def resume_current(self):
        plan=self.saved_plan
        if self.running or plan is None:return
        self.previous_result=self.final
        self._start(lambda progress:self.resumer(plan,progress),continuation=RESUME_NAMES[plan.mode])

    def _start(self,operation,*,continuation=None):
        self.running=True
        self.final=None
        self.last_error=None
        self.order.clear()
        self.ledger.delete(*self.ledger.get_children())
        self.set_result("")
        self.copy.configure(state="disabled")
        self.reveal.configure(state="disabled")
        self.load.configure(state="disabled")
        self.prepare_handoff.configure(state="disabled")
        self.resume.configure(state="disabled")
        self.button.configure(state="disabled")
        self.input.configure(state="disabled")
        self.branch_input.configure(state="disabled")
        self.status.set("正在使用当前副本。旧工作台无需关闭；请不要同时从旧工作台开始新任务。")
        if continuation:self.status.set(continuation+"。沿用原提交，不读取当前分支。")
        def worker():
            try:
                final=operation(lambda v:self.events.put(("progress",v)))
            except RunnerRejected as exc:
                self.events.put(("error",exc.code))
            except (OSError,ValueError,RuntimeError):
                self.events.put(("error","local_verification_runner_unavailable"))
            else:self.events.put(("final",final))
        Thread(target=worker,name="launchkit-local-verification",daemon=True).start()

    def row(self,phase,state,detail):
        key=self.order.get(phase)
        rec=(STAGES.get(phase,phase),state,detail)
        if key:self.ledger.item(key,values=rec)
        else:
            ordinal=list(STAGES).index(phase) if phase in STAGES else len(STAGES)
            keys=list(STAGES)
            index=sum(1 for k in self.order if k in keys and keys.index(k)<ordinal)
            key=self.ledger.insert("",index,values=rec)
            self.order[phase]=key
        self.ledger.see(key)

    def progress(self,event):
        phase,state=event.get("stage"),event.get("status")
        if phase in STAGES and state in STATES:
            detail=readable_reason(event.get("reason"))
            if phase=="startup" and state=="working" and not detail:detail="核对候选入口，尚未确认页面已打开"
            self.row(phase,STATES[state],detail)

    def _settle_progress(self):
        for phase,key in self.order.items():
            cells=self.ledger.item(key,"values")
            if cells[1] in ("正在处理","已登记"):
                self.row(phase,"本次已结束",cells[2] or "未单独收到完成判定")

    def finish(self,doc,*,already_checked=None):
        self.final=doc
        self.previous_result=None
        self.saved_plan=already_checked
        self.resume.configure(state="disabled")
        if already_checked is None and doc.get('status') in ('failed','partial','staged','interrupted') and output_path(doc.get('receipt'),'receipt') is not None:
            try:plan,local=self.reader(doc.get('id'))
            except RunnerRejected:pass
            else:
                if all(doc.get(k)==local.get(k) for k in ('id','repo','revision','archiveSha256','status','stage','reason')):self.saved_plan=plan
        phase,state=doc.get("stage"),doc.get("status")
        detail=readable_reason(doc.get("reason"))
        if phase in STAGES and state in STATES:
            self.row(phase,STATES[state],detail)
        archival=doc.get("archiveSha256")
        revision=doc.get("revision")
        if phase!="pin" and isinstance(revision,str) and HEX40.fullmatch(revision):
            self.row("pin","已固定官方提交",revision)
        if phase!="download" and isinstance(archival,str) and HEX64.fullmatch(archival):
            self.row("download","归档已核对",archival)
        seen=doc.get("observedPreviews")
        if (isinstance(seen,dict) and seen.get("schema")=="studio/observed-preview/v1"
            and isinstance(archival,str) and HEX64.fullmatch(archival) and seen.get("archiveSha256")==archival
            and isinstance(seen.get("entries"),list) and seen["entries"]):
            self.row("startup","页面已打开","只验证页面可访问，业务结果另行判定")
        elif "startup" in self.order and phase!="startup":
            self.row("startup","未验证页面打开","入口检查不等于项目已启动")
        if doc.get("singleActionVerified") is True and phase!="action":
            self.row("action","已有可复验动作","单项证据不等于完整流程")
        captured=doc.get("capturedSteps")
        if type(captured) is int and 0<captured<=8 and phase!="capture":
            self.row("capture","保留 "+str(captured)+" 个原生状态","详情以本次原始证据为准")
        kind=doc.get("kind")
        checked=doc.get("nativeDecodedCount")
        if (kind=="native-candidate" and doc.get("filmPass") is True and
            type(checked) is int and 0<checked<=100):
            self.row("screening","通过技术核对",str(checked)+" 个编码后的原生画面检查")
        short=KINDS.get(kind,KINDS["no-film"])
        if state=="staged":
            short="母版已通过技术核对，但尚未归档；本次没有正式交付文件。"
        elif kind=="no-film" and fixed_source_summary(doc):
            short="未生成影片；已保存固定源码与文档摘要。"
        self._settle_progress()
        lines=[short,doc.get("repo") or ""]
        sha=doc.get("revision")
        if isinstance(sha,str) and HEX40.fullmatch(sha):
            lines.append("固定提交："+sha)
        if isinstance(archival,str) and HEX64.fullmatch(archival):
            lines.append("归档 SHA-256："+archival)
        if type(doc.get("firstPass")) is bool:
            lines.append("本地记录："+("首次执行" if doc["firstPass"] else "已见项目复跑"))
        if detail:lines.append("原阶段："+(STAGES.get(phase,phase) or "")+" · "+detail)
        mode=doc.get('continuationMode')
        if mode in RESUME_NAMES:lines.append("本次为同一提交续做："+RESUME_NAMES[mode])
        if doc.get("privateReceipt") and output_path(doc["privateReceipt"],"privateReceipt") is not None:
            lines.append("独立恢复凭证："+doc["privateReceipt"])
        if self.saved_plan:lines.append("可以继续："+RESUME_NAMES[self.saved_plan.mode])
        for k,label in (("video","影片"),("still","资料截图"),("receipt","原判定"),("movieReceipt","影片来源"),("materialReceipt","截图来源")):
            v=doc.get(k)
            if output_path(v,k) is not None:
                lines.append(label+"："+v)
        lines.extend(fixed_source_summary(doc))
        self.set_result("\n".join(l for l in lines if l))
        self.status.set(short)
        self.copy.configure(state="normal")
        if self.evidence_path() is not None:self.reveal.configure(state="normal")
        if self.saved_plan:self.resume.configure(state="normal")

    def finish_error(self,code):
        self._settle_progress()
        if self.previous_result is not None:
            old=self.previous_result
            self.finish(old)
        self.last_error=code
        self.status.set("未启动或未收到可验证结果。"+(readable_reason(code) or "请检查副本运行组件。"))

    def poll(self):
        for _ in range(60):
            try: kind,data=self.events.get_nowait()
            except Empty:break
            if kind=="progress":
                self.progress(data)
                continue
            if kind=="final":self.finish(data)
            else:self.finish_error(data)
            self.running=False
            for w in (self.button,self.input,self.branch_input,self.load,self.prepare_handoff):w.configure(state="normal")
        self.window.after(100,self.poll)

    def copy_result(self):
        if self.final is None:return
        text=self.result.get("1.0","end-1c")
        if text:
            self.window.clipboard_clear()
            self.window.clipboard_append(text)
            self.status.set("已复制这次验收结果。")

    def evidence_path(self):
        if self.final is None:return None
        for k in ("movieReceipt","materialReceipt","receipt"):
            p=output_path(self.final.get(k),k)
            if p is not None:return p
        return None

    def open_evidence(self):
        p=self.evidence_path()
        if p is None:return
        try:os.startfile(str(p.parent))
        except OSError:self.status.set("暂时无法打开已验证的证据目录。")

    def close(self):
        if self.running:
            self.window.iconify()
            return
        self.window.destroy()


def main():
    window=tk.Tk()
    RepositoryDesktop(window)
    window.mainloop()
    return 0

if __name__=="__main__":
    raise SystemExit(main())


