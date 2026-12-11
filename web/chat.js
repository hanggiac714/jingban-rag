"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const form = $("chat-form"), input = $("question"), send = $("send");
  const messages = $("messages"), scrollArea = $("scroll-area");
  const SESSION_KEY = "beijing-guide.session";
  const PENDING_KEY = "beijing-guide.pending-request";
  const uuidLike=value=>typeof value==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
  function savedPending(){
    try{const p=JSON.parse(sessionStorage.getItem(PENDING_KEY)||"null");
      return p&&uuidLike(p.request_id)&&(!p.session_id||uuidLike(p.session_id))?{request_id:p.request_id,session_id:p.session_id||null}:null;
    }catch{return null;}
  }
  function savedSession() {
    try {
      const id = sessionStorage.getItem(SESSION_KEY);
      return id && /^[0-9a-f-]{36}$/i.test(id) ? id : null;
    } catch { return null; }
  }
  function rememberSession(id) {
    try { if (id) sessionStorage.setItem(SESSION_KEY,id); else sessionStorage.removeItem(SESSION_KEY); }
    catch { $("session-note").textContent = "当前浏览器无法保留会话编号，刷新后请开始新会话。"; }
  }
  let sessionId = savedSession(), busy = false, restoreFailed = false;
  let pendingRequest=savedPending();
  function rememberPending(value){
    pendingRequest=value?{request_id:value.request_id,session_id:value.session_id||null}:null;
    try{if(pendingRequest)sessionStorage.setItem(PENDING_KEY,JSON.stringify(pendingRequest));else sessionStorage.removeItem(PENDING_KEY);}
    catch{$("session-note").textContent="浏览器未能保留待确认请求，刷新后可能无法自动找回结果。";}
    $("pending-recovery").hidden=!pendingRequest;
  }
  const statusLabels = {answer:"资料回答",clarify:"补充一个条件",needs_review:"部分内容待核对",no_evidence:"暂未找到依据",no_published_data:"资料尚未发布",out_of_scope:"超出收录范围",unsupported:"暂不支持",greeting:"你好"};
  const topicLabels = {fees:"费用",materials:"材料",processing_time:"时限",channels:"办理渠道",validity:"有效期",eligibility:"办理条件",procedure:"流程",delivery:"领取方式",overview:"办理概况"};
  const element = (tag, className, value) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (value !== undefined) node.textContent = String(value);
    return node;
  };
  const scrollDown = () => { scrollArea.scrollTop = scrollArea.scrollHeight; };
  function setClarificationChoices(result) {
    const area = $("clarification-buttons");
    area.replaceChildren();
    for (const choice of globalThis.BeijingClarificationOptions?.getOptions(result) || []) {
      const button = element("button", "clarification-choice", choice.label);
      button.type = "button";
      button.dataset.clarificationChoice = "true";
      button.addEventListener("click", () => {
        if (busy || restoreFailed || pendingRequest) return;
        input.value = choice.message;
        syncControls();
        input.focus();
      });
      area.append(button);
    }
    $("clarification-choices").hidden = !area.childElementCount || busy || restoreFailed || Boolean(pendingRequest);
  }
  function syncControls() {
    input.disabled = busy || restoreFailed || Boolean(pendingRequest);
    send.disabled = busy || restoreFailed || Boolean(pendingRequest) || !input.value.trim();
    send.textContent = busy ? "处理中…" : "发送 ↑";
    $("counter").textContent = `${input.value.length} / 1500`;
    document.querySelectorAll("#new-chat,.mobile-new-chat").forEach(button=>{button.disabled=busy;});
    document.querySelectorAll("[data-question]").forEach(button=>{button.disabled=busy||Boolean(pendingRequest);});
    document.querySelectorAll(".retry").forEach(button=>{button.disabled=busy||!pendingRequest||button.dataset.requestId!==pendingRequest.request_id;});
    $("recover-pending").disabled=busy||!pendingRequest;
    $("pending-recovery").hidden=!pendingRequest;
    document.querySelectorAll("[data-clarification-choice]").forEach(button=>{button.disabled=busy||restoreFailed||Boolean(pendingRequest);});
    $("clarification-choices").hidden=!$("clarification-buttons").childElementCount||busy||restoreFailed||Boolean(pendingRequest);
  }
  function newChat() {
    if (busy) return;
    sessionId = null;
    restoreFailed = false;
    rememberPending(null);
    rememberSession(null);
    $("session-note").textContent = "已开始新会话，不沿用上一事项的条件。";
    messages.replaceChildren();
    setClarificationChoices(null);
    $("welcome").hidden = false;
    input.value = "";
    syncControls();
    scrollArea.scrollTop = 0;
    input.focus();
  }
  $("new-chat").addEventListener("click", newChat);
  const mobileNew = element("button", "mobile-new-chat", "新会话");
  mobileNew.type = "button";
  mobileNew.addEventListener("click", newChat);
  document.querySelector(".topbar").append(mobileNew);
  input.addEventListener("input", syncControls);
  input.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
      event.preventDefault();
      if (!send.disabled) form.requestSubmit();
    }
  });
  document.querySelectorAll("[data-question]").forEach(button => button.addEventListener("click", () => {
    input.value = button.dataset.question;
    syncControls();
    input.focus();
  }));
  function officialUrl(raw) {
    try {
      const url = new URL(raw);
      return url.protocol === "https:" && (url.hostname === "gov.cn" || url.hostname.endsWith(".gov.cn")) ? url.href : null;
    } catch { return null; }
  }
  function showSources(parent, sources) {
    const nodes = new Map();
    if (!sources.length) return nodes;
    const list = element("div", "sources");
    sources.forEach((source, index) => {
      const details = element("details", "source");
      details.append(element("summary", "", `[${source.citation_number || index + 1}] ${source.title || "参考来源"}`));
      const content = element("div", "source-content");
      const url = officialUrl(source.url);
      if (url) {
        const link = element("a", "", "打开官方原文 ↗");
        link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer";
        content.append(link);
      }
      const meta = [source.page_date ? `页面日期：${source.page_date}` : "页面未标日期"];
      if (Array.isArray(source.evidence_lines) && source.evidence_lines.length) meta.push(`摘录行号：${source.evidence_lines.join("、")}`);
      content.append(element("div", "source-meta", meta.join(" · ")));
      if (source.text) content.append(element("blockquote", "source-quote", source.text));
      details.append(content); list.append(details);
      nodes.set(source.citation_number || index + 1,details);
    });
    parent.append(list);
    return nodes;
  }
  function assistantFrame(status) {
    const turn = element("article", `turn assistant-turn${status === "clarify" ? " clarify" : ""}`);
    const meta = element("div", "assistant-meta");
    meta.append(element("span", "assistant-mark", "京"), element("span", "", "办事助手"));
    if (status) meta.append(element("span", `status-tag ${status === "needs_review" ? "review" : ""}`, statusLabels[status] || "处理结果"));
    turn.append(meta); messages.append(turn);
    return turn;
  }
  function showFeedback(turn, result, previous) {
    if (!result.turn_id || !["answer","needs_review"].includes(result.status)) return;
    const controls = element("div", "feedback-controls");
    const status = element("span", "feedback-status", previous ? "已保存反馈" : "这条回答有帮助吗？");
    status.setAttribute("role","status");
    const helpful = element("button", "feedback-button", "有帮助");
    const unhelpful = element("button", "feedback-button", "需要改进");
    helpful.type = unhelpful.type = "button";
    let rating = previous?.rating || null;
    const details = element("details", "feedback-details");
    details.append(element("summary", "", "补充说明"));
    const comment = element("textarea", "feedback-comment");
    comment.maxLength = 2000; comment.rows = 2;
    comment.placeholder = "哪里有误，或还希望了解什么？（选填）";
    comment.setAttribute("aria-label","反馈说明");
    comment.value = previous?.comment || "";
    const save = element("button", "feedback-button", "保存说明");
    save.type = "button";
    details.append(comment,save);
    function mark() {
      helpful.setAttribute("aria-pressed",String(rating === "helpful"));
      unhelpful.setAttribute("aria-pressed",String(rating === "unhelpful"));
    }
    async function saveFeedback(nextRating) {
      helpful.disabled = unhelpful.disabled = save.disabled = true;
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(),15000);
      try {
        const response = await fetch("/api/feedback", {method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({session_id:result.session_id,turn_id:result.turn_id,rating:nextRating,comment:comment.value.trim()}),signal:controller.signal});
        if (!response.ok) throw new Error("feedback unavailable");
        rating = nextRating; mark(); status.textContent = "已保存反馈";
      } catch { status.textContent = "反馈未保存，请重试"; }
      finally { window.clearTimeout(timeout); helpful.disabled = unhelpful.disabled = save.disabled = false; }
    }
    helpful.addEventListener("click",() => saveFeedback("helpful"));
    unhelpful.addEventListener("click",() => saveFeedback("unhelpful"));
    save.addEventListener("click",() => saveFeedback(rating || "unhelpful"));
    mark(); controls.append(status,helpful,unhelpful,details); turn.append(controls);
  }
  function showAnswer(result, elapsed, feedback = null) {
    setClarificationChoices(result);
    const turn = assistantFrame(result.status);
    const grouped = globalThis.BeijingAnswerGroups?.groupAnswer(result);
    let sourceNodes = new Map();
    if (grouped) {
      const answer = element("div","answer answer-grouped");
      if (grouped.intro) answer.append(element("div","answer-intro",grouped.intro));
      for (const group of grouped.groups) {
        const section = element("section","answer-section");
        section.append(element("h3","answer-section-title",group.label));
        const list = element("ul","answer-items");
        for (const item of group.items) {
          const row = element("li","answer-item");
          row.append(element("span","answer-item-text",item.text));
          for (const number of item.citations) {
            const citation = element("button","citation-link",`[${number}]`);
            citation.type="button"; citation.setAttribute("aria-label",`查看来源 ${number}`);
            citation.addEventListener("click",()=>{
              const source = sourceNodes.get(number);
              if (source) { source.open=true; source.scrollIntoView({block:"nearest",behavior:"smooth"}); source.querySelector("summary").focus({preventScroll:true}); }
            });
            row.append(citation);
          }
          list.append(row);
        }
        section.append(list); answer.append(section);
      }
      const original = element("details","original-answer");
      original.append(element("summary","","查看完整原始回答"),element("div","original-answer-text",result.answer));
      answer.append(original); turn.append(answer);
    } else turn.append(element("div", "answer", result.answer || "这次未能取得回答，请重试。"));
    const unresolved = (Array.isArray(result.unresolved_topics) ? result.unresolved_topics : []).map(key => topicLabels[key]).filter(Boolean);
    if (unresolved.length) turn.append(element("div", "coverage", `仍待核对：${unresolved.join("、")}`));
    sourceNodes = showSources(turn, Array.isArray(result.sources) ? result.sources : []);
    turn.append(element("div", "turn-foot", `本次用时 ${elapsed.toFixed(1)} 秒`));
    showFeedback(turn,result,feedback);
  }
  async function submit(message, retryTurn = null, requestId = crypto.randomUUID()) {
    if (busy || !message.trim() || (pendingRequest&&pendingRequest.request_id!==requestId)) return;
    setClarificationChoices(null);
    rememberPending({request_id:requestId,session_id:sessionId});
    $("recovery-note").textContent="本次问题的结果尚未确认。";
    busy = true;
    $("welcome").hidden = true;
    if (retryTurn) retryTurn.remove();
    else {
      const user = element("article", "turn user-turn");
      user.append(element("div", "user-bubble", message));
      messages.append(user);
    }
    input.value = "";
    syncControls();
    const pending = assistantFrame();
    pending.setAttribute("role", "status");
    const loading = element("div", "loading-line"), loadingText = element("span", "", "正在核对你的问题…");
    loading.append(element("span", "spinner"), loadingText); pending.append(loading);
    const start = performance.now();
    const timer = window.setInterval(() => {
      loadingText.textContent = `正在核对问题与资料 · 已等待 ${Math.floor((performance.now() - start) / 1000)} 秒`;
    }, 1000);
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 240000);
    scrollDown();
    try {
      const body = {message,request_id:requestId};
      if (sessionId) body.session_id = sessionId;
      const response = await fetch("/api/chat", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),signal:controller.signal});
      let result;
      try { result = await response.json(); } catch { throw new Error("服务未返回可读取的结果，请稍后重试。"); }
      if (!response.ok) {
        const detail = result.detail;
        if (detail && typeof detail === "object" && detail.session_id) { sessionId = detail.session_id; rememberSession(sessionId); rememberPending({request_id:requestId,session_id:sessionId}); }
        if (response.status === 404) { sessionId = null; rememberSession(null); rememberPending(null); throw new Error("会话已过期，请开始新会话。"); }
        throw new Error(typeof detail === "string" ? detail : detail?.message || "这次请求未完成，请稍后重试。");
      }
      sessionId = result.session_id || sessionId;
      rememberSession(sessionId);
      rememberPending(null);
      pending.remove();
      showAnswer(result, (performance.now() - start) / 1000);
    } catch (error) {
      pending.remove();
      const turn = assistantFrame();
      const box = element("div", "answer error", error.name === "AbortError" ? "等待时间较长，连接已结束，但原请求可能仍在处理。可以查询结果，或重试同一问题。" : error.name === "TypeError" ? "连接中断，上次问题的结果尚未确认。" : error.message || "连接失败，请检查本地服务后重试。");
      const retry = element("button", "retry", "重试此问题");
      retry.type = "button";
      retry.dataset.requestId=requestId;
      retry.addEventListener("click", () => submit(message, turn, requestId));
      if(pendingRequest)box.append(retry); turn.append(box);
    } finally {
      window.clearInterval(timer); window.clearTimeout(timeout);
      busy = false; syncControls(); input.focus(); scrollDown();
    }
  }
  form.addEventListener("submit", event => { event.preventDefault(); submit(input.value.trim()); });
  async function checkHealth() {
    const refresh = $("refresh-health");
    refresh.disabled = true;
    $("health-label").textContent = "正在检查连接";
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch("/health", {signal:controller.signal});
      if (!response.ok) throw new Error("dependency unavailable");
      const result = await response.json();
      $("health-label").textContent = result.retrieval_mode === "direct_fields" ? "服务已连接 · 字段参考模式" : result.data_mode === "draft" ? "服务已连接 · 开发资料" : "服务已连接";
      $("health-dot").className = "dot ok";
    } catch {
      $("health-label").textContent = "检索服务尚未就绪";
      $("health-dot").className = "dot error";
    } finally { window.clearTimeout(timeout); refresh.disabled = false; }
  }
  $("refresh-health").addEventListener("click", checkHealth);
  async function restoreSession() {
    if (!sessionId) return;
    busy = true; setClarificationChoices(null); syncControls();
    $("session-note").textContent = "正在恢复本页会话…";
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(),20000);
    try {
      const response = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`,{signal:controller.signal});
      if (response.status === 404) {
        sessionId = null; rememberSession(null);
        $("session-note").textContent = "原会话已过期，可以开始新的咨询。";
        return;
      }
      if (!response.ok) throw new Error("restore unavailable");
      const state = await response.json();
      const turns = Array.isArray(state.turns) ? state.turns : [];
      $("welcome").hidden = turns.length > 0;
      turns.forEach(saved => {
        const user = element("article","turn user-turn");
        user.append(element("div","user-bubble",saved.message)); messages.append(user);
        showAnswer(saved.response,saved.response.timings?.total_seconds || 0,saved.feedback);
      });
      $("session-note").textContent = turns.length >= 100 ? "已恢复最近100轮对话，已确认条件继续保留。" : "已恢复本页会话，可以继续补充条件或提问。";
      scrollDown();
    } catch {
      restoreFailed = true;
      $("session-note").textContent = "历史记录暂未加载，请刷新重试或开始新会话。";
    } finally { window.clearTimeout(timeout); busy = false; syncControls(); }
  }
  async function recoverPending(){
    if(busy||!pendingRequest)return;
    busy=true;syncControls();$("recovery-note").textContent="正在查询上次问题的结果…";
    const controller=new AbortController(),timeout=window.setTimeout(()=>controller.abort(),20000);
    try{
      const p=pendingRequest;
      const query=p.session_id?`?session_id=${encodeURIComponent(p.session_id)}`:"";
      const response=await fetch(`/api/requests/${encodeURIComponent(p.request_id)}${query}`,{cache:"no-store",signal:controller.signal});
      if(response.status===404){$("recovery-note").textContent="暂未找到可恢复记录，可能未收到请求或会话已过期。可稍后再查询，或开始新会话。";return;}
      if(!response.ok)throw new Error("recovery unavailable");
      const data=await response.json();
      if(response.status===202){$("recovery-note").textContent=data.status==="session_busy"?"原会话正在处理请求，请稍后查询结果。":"上次问题还没有已保存的回答，可稍后再查询，或开始新会话后重新输入。";return;}
      if(data.status!=="saved"||data.request_id!==p.request_id||!uuidLike(data.session_id))throw new Error("invalid recovery");
      sessionId=data.session_id;rememberSession(sessionId);rememberPending(null);
      messages.replaceChildren();restoreFailed=false;
      await restoreSession();
    }catch{$("recovery-note").textContent="原请求结果暂时无法查询，请稍后重试；没有重新提交问题。";}
    finally{window.clearTimeout(timeout);busy=false;syncControls();scrollDown();}
  }
  $("recover-pending").addEventListener("click",recoverPending);
  syncControls(); checkHealth(); if(pendingRequest)recoverPending();else restoreSession();
})();
