(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const form = el("launch-form"), start = el("launch-start"), section = el("launch-result");
  const phase = el("launch-phase"), detail = el("launch-detail"), error = el("launch-error");
  const video = el("launch-video"), links = el("launch-links"), filmLink = el("launch-film-link");
  const receipt = el("launch-receipt"), refresh = el("launch-refresh"), version = el("launch-version");
  const validTask = id => typeof id === "string" && /^diag-[a-f0-9]{18}$/.test(id);
  const validFilm = id => typeof id === "string" && /^[a-f0-9]{16}$/.test(id);
  const storageKey = "launchkit-current-job";
  let active = null, interval = null, epoch = 0;
  const stages = {
    pin:["正在确认项目版本","普通仓库链接使用 GitHub 的默认分支。"],
    download:["正在下载这个版本","下载结束后会检查项目能否打开。"],
    research:["正在了解这个项目","正在找它的主要用途和可演示的操作。"],
    build:["正在准备打开产品","正在检查可用的运行文件。"],
    startup:["正在尝试打开产品","只有打开真实产品后才会尝试操作。"],
    release:["正在查找作者发布的网页","只查找与源码同版本的发布文件。"],
    action:["正在试用产品","正在尝试可安全演示的操作。"],
    result:["正在核对操作结果","需要确认同样的操作能再次得到同样的结果。"],
    capture:["正在录制真实操作","会保留操作前后的画面。"],
    director:["正在整理录制画面","正在挑选能解释产品用途的镜头。"],
    edit:["正在剪辑视频","正在把操作和结果编排成片。"],
    screening:["正在检查视频","正在核对视频里仍能否看清操作和结果。"],
    delivery:["正在准备观看链接","视频通过检查后会显示在这里。"]
  };
  const failure = {
    pin:"没能确认这个公开仓库的版本。",
    download:"没能完整下载这个版本的源码。",
    research:"没能读出足够的项目信息。",
    build:"没能准备好可运行的产品。",
    startup:"没能打开真实产品。",
    release:"没找到可以运行的同版本发布文件。",
    action:"打开了页面，但没找到能安全完成的产品操作。",
    result:"没能反复确认操作得到了真实结果。",
    capture:"已有操作记录，但没能录全。",
    director:"录到了操作，但没能把它整理成完整演示。",
    edit:"没能剪出通过检查的视频。",
    screening:"视频没有通过结果画面检查。",
    delivery:"没能交付可播放的视频。"
  };
  function label(t, why) { phase.textContent = t; detail.textContent = why; }
  function putError(text) { error.textContent = text; error.hidden = !text; }
  function busy(value) { start.disabled = value; start.textContent = value ? "正在制作…" : "开始制作"; }
  function link(node, value) {
    node.hidden = !value;
    if (value) node.href = value; else node.removeAttribute("href");
  }
  function syncLinks() { links.hidden = [filmLink, receipt, refresh].every(n => n.hidden); }
  function showMedia(media) {
    video.hidden = !media;
    link(filmLink,media);
    if (media) {
      if (video.getAttribute("src") !== media) video.setAttribute("src",media);
    } else if (video.hasAttribute("src")) {
      video.removeAttribute("src");
      video.load();
    }
  }
  function choose(row) {
    const recovery = row.automaticRecovery || {};
    const author = recovery.authorPreview || {}, partial = recovery.partialAction || {}, editorial = recovery.editorial || {};
    if (row.status === "candidate" && row.filmPass === true && validFilm(row.nativeCandidate) &&
        row.sourceCoverage === "exact-public-browser-subset")
      return ["原网页的实拍","从同一版本取得了演示所需的原网页文件，没有完整下载仓库，大图未全部包含。可核对真实操作；样片质量和发布权利仍需确认。","/review-media/"+row.nativeCandidate+"/film.mp4"];
    if (row.status === "candidate" && row.filmPass === true && validFilm(row.nativeCandidate))
      return ["实拍候选片","可核对真实操作和结果。是否达到样片标准、能否公开发布，仍需人工确认。","/review-media/"+row.nativeCandidate+"/film.mp4"];
    if (row.status === "author_candidate" && validFilm(row.nativeCandidate) ||
        author.status === "candidate" && validFilm(author.nativeCandidate)) {
      const id = row.status === "author_candidate" && validFilm(row.nativeCandidate) ? row.nativeCandidate : author.nativeCandidate;
      return ["作者发布版的实拍候选片","演示来自作者发布的同版本网页。此次没有从源码成功启动产品。","/review-media/"+id+"/film.mp4"];
    }
    if (row.status === "staged" && validFilm(row.stagedCandidate))
      return ["本机暂存预览","这是未正式归档的预览，不代表通过验收。","/staged-media/"+row.stagedCandidate+"/film.mp4"];
    if (partial.status === "candidate" && partial.diagnosis === row.id)
      return ["部分操作画面","只有部分操作得到确认，不是完整实拍成片。","/diagnosis/"+row.id+"/partial-action/film.mp4"];
    if (editorial.status === "candidate" && editorial.diagnosis === row.id)
      return ["非实拍资料片","使用有明确授权的项目资料；没有验证真实产品操作，不计为自动出片。","/diagnosis/"+row.id+"/documentary/film.mp4"];
    if (editorial.status === "material" && editorial.diagnosis === row.id)
      return ["保留了项目资料","只获得了授权图片，没有实拍视频。"];
    if (row.reason === "project_requires_isolated_service" || row.reason === "server_rendering_required_for_routed_template")
      return ["这个项目需要启动后端","已下载源码，但本次没有安全启动原项目后端，所以没有录制成片。"];
    if (typeof row.status === "string" && row.status.startsWith("fixture_"))
      return ["仅用于测试","这是自制测试样例，不是陌生仓库的交付片。"];
    if (row.reason === "native_comparison_completed_but_application_reported_error")
      return ["已确认比较结果","两份表格确实比对出了差异，但软件运行时仍然报错，这次没有出片。"];
    if (row.reason === "native_comparison_completed_but_video_evidence_incomplete")
      return ["已确认比较结果","确认了两份表格的差异，但视频里的完整操作没有录清，这次没有出片。"];
    const why = failure[row.stage] || "现有证据不足，无法交付真实操作视频。";
    return ["这次没有自动出片", row.sourceCoverage === "exact-public-browser-subset"
      ? "已取得同一版本的部分网页文件。"+why : why];
  }
  function show(row, running) {
    section.hidden = false;
    el("launch-repository").textContent = typeof row.repo === "string" ? row.repo : "";
    const sha = typeof row.revision === "string" && /^[a-f0-9]{40}$/.test(row.revision) ? row.revision : "";
    version.hidden = !sha;
    version.textContent = sha ? "本次源码版本："+sha : "";
    refresh.hidden = true;
    if (running) {
      const entry = row.reason === "checking_same_version_browser_files"
        ? ["正在取得网页文件","完整源码包太大，改查同一版本的网页文件。"] : stages[row.stage];
      label(...(Array.isArray(entry) ? entry : ["正在制作","完成后会显示结果。"]));
      showMedia(null);
      link(receipt,null);
    } else {
      const result = choose(row);
      label(result[0],result[1]);
      showMedia(result[2] || null);
      link(receipt,validTask(row.id) ? "/diagnosis/"+row.id+"/receipt.json" : null);
    }
    syncLinks();
  }
  async function json(url, opts = {}) {
    const response = await fetch(url,{cache:"no-store",...opts});
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }
  function save(id) { try { sessionStorage.setItem(storageKey,id); } catch {} }
  async function poll(id, token) {
    try {
      const value = await json("/api/launch/"+id);
      if (token !== epoch) return;
      if (!value || typeof value.busy !== "boolean" || value.current?.id !== id) throw new Error("unverified");
      show(value.current,value.busy);
      busy(value.busy);
      if (value.busy) interval = setTimeout(() => poll(id,token),1800);
    } catch {
      if (token !== epoch) return;
      label("没有读到当前进度","已有任务不会因此重新开始。可以再读取一次。");
      refresh.hidden = false;
      syncLinks();
      busy(false);
    }
  }
  function track(id) {
    clearTimeout(interval);
    active = id;
    save(id);
    show({id,stage:"pin"},true);
    busy(true);
    poll(id,++epoch);
  }
  refresh.addEventListener("click",() => { if (validTask(active)) track(active); });
  form.addEventListener("submit",async e => {
    e.preventDefault();
    const url = el("launch-url").value.trim(), prompt = el("launch-prompt").value.trim();
    if (!/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(?:[\/?#].*)?$/.test(url)) {
      putError("请填写 https://github.com/ 开头的公开仓库链接。");
      return;
    }
    putError("");
    busy(true);
    try {
      const session = document.querySelector('meta[name="session"]').content;
      const data = await json("/api/launch",{
        method:"POST",headers:{"content-type":"application/json","x-session":session},
        body:JSON.stringify(prompt ? {url,prompt} : {url})
      });
      if (!validTask(data?.id)) throw new Error("unverified");
      track(data.id);
    } catch (err) {
      putError(err.message === "409" ? "已有任务正在运行，等它结束后再开始。" :
        err.message === "400" ? "未开始：请检查公开仓库链接或提示词。" :
        "没能确认任务已开始。请稍后再试，或查看历史与诊断。");
      busy(false);
    }
  });
  try { const id = sessionStorage.getItem(storageKey); if (validTask(id)) track(id); } catch {}
})();
