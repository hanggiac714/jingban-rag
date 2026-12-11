"use strict";
(() => {
  const $=id=>document.getElementById(id);
  const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e;};
  let supplementary=[];
  const titleLabels={eligibility:"办理条件",materials:"材料",notes:"补充说明",
    procedure:"办理步骤",processing_time:"办理时限",fees:"费用",channels:"办理渠道",
    validity:"证件有效期",delivery:"领取方式",offline_materials:"线下材料"};
  function displayTitle(source){
    return String(source.title||"").replace(/([：:]\s*)([a-z_]+)$/,(_match,separator,kind)=>
      Object.hasOwn(titleLabels,kind)?separator+titleLabels[kind]:_match);
  }
  function sourceLink(card,value){
    if(!value)return;
    try{const url=new URL(value);if(url.protocol==="https:"&&url.hostname.endsWith(".gov.cn")&&!url.username&&!url.password){const link=node("a","查看官方来源 ↗");link.href=url.href;link.target="_blank";link.rel="noopener noreferrer";card.append(link);}}catch(_error){}
  }
  function filterSupplemental(){
    const query=$("supplemental-search").value.trim().toLowerCase();
    const rows=supplementary.filter(s=>[s.title,displayTitle(s),s.district,s.scope,s.status].join(" ").toLowerCase().includes(query));
    $("supplemental-documents").replaceChildren();
    $("supplemental-count").textContent="显示 "+rows.length+" / "+supplementary.length+" 条记录";
    for(const s of rows){
      const card=node("article",undefined,"document");
      card.append(node("span",s.status,"tag"),node("h3",displayTitle(s)),node("p",s.scope),
        node("p","核查日期："+(s.checked_on||"未记录")+"；来源页显示日期："+(s.source_display_date||"未确认")));
      sourceLink(card,s.source_url);$("supplemental-documents").append(card);
    }
  }
  async function load(){
    $("refresh").disabled=true;$("status").textContent="正在读取资料清单…";
    $("overview").hidden=true;$("restart").hidden=true;
    $("supplemental-section").hidden=true;supplementary=[];$("supplemental-documents").replaceChildren();
    $("overview").replaceChildren();$("documents").replaceChildren();$("limits").replaceChildren();
    try{
      const response=await fetch("/api/knowledge",{cache:"no-store"});
      if(!response.ok)throw new Error("资料清单暂时无法读取，请稍后刷新。");
      const data=await response.json();
      for(const [value,label] of [[data.loaded_documents,"已加载资料"],[data.consultable_documents,"当前可供查阅参考"],[data.published_documents,"已发布且核验的资料"]]){
        const box=node("div",undefined,"metric");box.append(node("strong",value),node("span",label));$("overview").append(box);
      }
      $("overview").hidden=false;$("restart").hidden=!data.restart_required;
      $("status").textContent=data.data_mode==="draft"?"当前为开发资料模式，可查阅参考不代表现行性或个人资格已核实。":"当前为正式资料模式，仅已发布并开放的资料可用于咨询。";
      for(const text of data.limitations)$("limits").append(node("li",text));
      for(const d of data.documents){
        const card=node("article",undefined,"document");card.append(node("span",d.status,"tag"),node("h3",d.title),
          node("p","章节："+(d.sections.length?d.sections.join(" · "):"暂无可展示的字段")),
          node("p","来源页显示日期："+(d.source_display_date||"未确认")),node("p","采集日期："+(d.collected_on||"未记录")));
        sourceLink(card,d.source_url);
        $("documents").append(card);
      }
      const extra=data.supplemental;
      if(extra){
        supplementary=extra.sources||[];
        $("supplemental-summary").textContent=extra.mode==="not_exposed_in_published_mode"?"当前正式资料模式未开放开发补充参考。":extra.records+" 条记录，其中办公参考 "+extra.office_records+" 条。"+extra.description+" 核查日期不等于现行性已确认。";
        $("supplemental-section").hidden=false;filterSupplemental();
      }
    }catch(error){$("status").textContent="资料清单暂时无法读取，请稍后刷新。当前无法确认收录数量。";$("overview").hidden=true;$("overview").replaceChildren();$("documents").replaceChildren();$("limits").replaceChildren();}
    finally{$("refresh").disabled=false;}
  }
  $("refresh").addEventListener("click",load);load();
  $("supplemental-search").addEventListener("input",filterSupplemental);
})();
