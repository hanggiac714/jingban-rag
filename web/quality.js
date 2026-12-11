"use strict";
(() => {
  const $=id=>document.getElementById(id),labels={helpful:"有帮助",unhelpful:"需要改进"};
  const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e;};
  let offset=0,total=0,selected=null,detailSequence=0,busy=false;
  const limit=20;
  function status(text,error=false){$("status").textContent=text;$("status").classList.toggle("error",error);}
  function controls(){ $("rating").disabled=$("refresh").disabled=busy;$("previous").disabled=busy||offset===0;$("next").disabled=busy||offset+limit>=total||offset+limit>10000; }
  async function api(path){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),15000);try{const r=await fetch(path,{signal:controller.signal});const data=await r.json();if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:"反馈暂时不可用");return data;}finally{clearTimeout(timer);}}
  function paragraph(parent,label,text,cls="text"){parent.append(node("h3",label),node("div",text||"未填写",cls));}
  function showSource(parent,source){
    const details=node("details",undefined,"source");details.append(node("summary",`[${source.citation_number||"?"}] ${source.title||"参考来源"}`));
    try{const u=new URL(source.url);if(u.protocol==="https:"&&(u.hostname==="gov.cn"||u.hostname.endsWith(".gov.cn"))){const a=node("a","打开官方原文 ↗");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";details.append(a);}}catch{}
    details.append(node("p",`页面日期：${source.page_date||"未标明"}；保存的引用版本：${source.version_id||"未记录"}`,"muted"));
    if(Array.isArray(source.evidence_lines))details.append(node("p",`摘录行号：${source.evidence_lines.join("、")}`,"muted"));
    details.append(node("div",source.text||"未保存摘录","text"));parent.append(details);
  }
  async function select(turnId){
    selected=turnId;const sequence=++detailSequence;
    document.querySelectorAll(".record").forEach(e=>e.classList.toggle("selected",e.dataset.turn===turnId));
    status("正在读取当时保存的回答…");
    try{
      const data=await api(`/api/quality/feedback/${encodeURIComponent(turnId)}`);if(sequence!==detailSequence)return;
      const box=$("detail");box.replaceChildren(node("h2","反馈与当时回答"));
      paragraph(box,labels[data.feedback.rating]||"反馈",data.feedback.comment,"text feedback");
      box.append(node("p",`反馈记录时间（数据库时间）：${data.feedback.updated_at}`,"muted"));
      paragraph(box,"本轮提问",data.question);paragraph(box,"当时保存的回答",data.response.answer,"text answer");
      box.append(node("h3","当时引用与版本"));
      if(!data.response.sources?.length)box.append(node("p","该轮未保存来源。","muted"));
      for(const source of data.response.sources||[])showSource(box,source);
      const context=node("details",undefined,"context");context.append(node("summary",`截至本轮的${data.context_truncated?"最近":""}${data.context.length}轮上下文`));
      for(const turn of data.context){paragraph(context,"用户",turn.question);paragraph(context,"助手",turn.response.answer);}
      box.append(context,node("p","复核时请区分资料缺口、条件理解、检索和答案表述。本页不会自动判错或更新知识库。","muted"));status("已读取保存的记录，未重新生成答案。");
    }catch(e){if(sequence===detailSequence){$("detail").replaceChildren(node("h2","记录未加载"),node("p",e.message,"error"));status(e.message,true);}}
  }
  async function listing(){
    if(busy)return;busy=true;controls();detailSequence++;selected=null;$("records").replaceChildren();$("detail").replaceChildren(node("h2","选择一条反馈查看"));status("正在加载反馈…");
    try{const data=await api(`/api/quality/feedback?rating=${encodeURIComponent($("rating").value)}&offset=${offset}&limit=${limit}`);total=data.total;$("records").replaceChildren();
      for(const item of data.items){const button=node("button",item.question_preview,"record");button.type="button";button.dataset.turn=item.turn_id;button.append(node("small",`${labels[item.rating]} · ${item.updated_at}`));button.addEventListener("click",()=>select(item.turn_id));$("records").append(button);}
      if(!data.items.length)$("records").append(node("p","当前筛选没有反馈。可在聊天回答下方保存评分及说明。","muted"));
      $("page").textContent=`第 ${Math.floor(offset/limit)+1} 页 · 共 ${total} 条`;status(`已加载 ${data.items.length} 条反馈。`);
    }catch(e){total=0;$("page").textContent="未加载";$("records").replaceChildren(node("p",e.message,"error"));status(e.message,true);}finally{busy=false;controls();}
  }
  $("rating").addEventListener("change",()=>{offset=0;listing();});$("refresh").addEventListener("click",()=>listing());
  $("previous").addEventListener("click",()=>{offset=Math.max(0,offset-limit);listing();});$("next").addEventListener("click",()=>{offset+=limit;listing();});listing();
})();
