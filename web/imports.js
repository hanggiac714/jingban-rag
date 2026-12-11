(() => {
  const $ = id => document.getElementById(id);
  let preview = null, shown = 0, busy = false, excluded = new Set();
  const status = (text, error = false) => {$("status").textContent = text; $("status").classList.toggle("error",error);};
  const lock = value => {busy=value; document.querySelectorAll("button,input").forEach(e=>{e.disabled=value;});};
  async function request(path,options={}) {
    const controller=new AbortController(); const timeout=setTimeout(()=>controller.abort(),120000);
    try {
      const response=await fetch(path,{...options,signal:controller.signal});
      const data=await response.json();
      if(!response.ok) throw new Error(typeof data.detail==="string"?data.detail:"输入或文件未通过检查，请核对后重试。");
      return data;
    } finally {clearTimeout(timeout);}
  }
  function showMore() {
    const end=Math.min(shown+50,preview.blocks.length);
    for(let i=shown;i<end;i++) {
      const block=preview.blocks[i], article=document.createElement("article"); article.className="block "+block.kind;
      const location=document.createElement("small");
      location.textContent=`段落 ${i+1} · `+Object.entries(block.location).map(([k,v])=>`${({page:"PDF页",page_line:"页内行",word_block:"Word正文块",table_row:"表格行",style:"样式",html_block:"网页块",tag:"标签",file_line:"文件行",original_line:"快照原行"})[k]||k}：${v??"—"}`).join(" / ");
      const text=document.createElement("pre"); text.textContent=block.text; article.append(location,text); $("blocks").append(article);
      const label=document.createElement("label"), check=document.createElement("input"); check.type="checkbox"; check.setAttribute("aria-label",`排除段落 ${i+1}`);
      check.addEventListener("change",()=>{check.checked?excluded.add(block.block_id):excluded.delete(block.block_id); article.classList.toggle("excluded",check.checked);});
      label.className="exclude"; label.append(check,document.createTextNode("排除此段非正文内容")); article.append(label);
    }
    shown=end; $("more").hidden=shown>=preview.blocks.length;
  }
  function showPreview(data) {
    preview=data; shown=0; excluded=new Set(); $("blocks").replaceChildren(); $("warnings").replaceChildren();
    data.warnings.forEach(message=>{const li=document.createElement("li"); li.textContent=message; $("warnings").append(li);});
    $("summary").textContent=`${data.filename} · ${data.blocks.length} 个提取块 · ${data.character_count} 字 · 未执行OCR`;
    $("preview").hidden=false; $("metadata").hidden=!data.blocks.length; $("result").hidden=true;
    $("source-check-section").hidden=false;$("source-check-status").textContent="尚未核查。填写官方来源地址后，可同时按URL比对。";$("source-check-results").replaceChildren();
    $("title").value=data.title||""; $("source").value=data.source_url||""; $("doc-id").value=""; $("date").value=""; $("confirmed").checked=false;
    showMore(); status("解析完成。请先检查预览，再生成待审候选。");
  }
  async function run(operation) {
    if(busy) return; lock(true);
    try {await operation();} catch(error) {status(error.name==="AbortError"?"操作超时，未确认结果，请稍后重新尝试。":error.message,true);} finally {lock(false);}
  }
  $("parse-file").addEventListener("click",()=>run(async()=>{
    const file=$("file").files[0]; if(!file) throw new Error("请先选择文件。");
    if(file.size>12*1024*1024) throw new Error("文件不能超过12MB。");
    status("正在解析文件…");
    showPreview(await request("/api/imports/file?filename="+encodeURIComponent(file.name),{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:file}));
  }));
  $("parse-web").addEventListener("click",()=>run(async()=>{
    status("正在读取官方网页…");
    showPreview(await request("/api/imports/web",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url:$("url").value.trim()})}));
  }));
  $("more").addEventListener("click",showMore);
  $("source").addEventListener("input",()=>{$("source-check-results").replaceChildren();$("source-check-status").textContent="来源地址已修改，请重新核查。";});
  $("source-check").addEventListener("click",()=>run(async()=>{
    if(!preview)throw new Error("请先解析资料。");
    $("source-check-results").replaceChildren();$("source-check-status").textContent="正在核查本地登记…";
    try{
      const data=await request(`/api/imports/${preview.preview_id}/source-check`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({source_url:$("source").value.trim()||null})});
      const labels={same_url:"同一官方URL（不代表正文未变）",same_raw_file:"原始文件字节相同",same_saved_snapshot:"与留存文本快照字节相同"};
      $("source-check-status").textContent=`核查 ${data.checked_documents} 份指南、${data.checked_references} 条补充记录，找到 ${data.matched_records} 条匹配。`+(data.source_url_checked?"":"本次未填写URL，仅按文件字节核查。")+data.limitations;
      for(const match of data.matches){const li=document.createElement("li");li.textContent=match.source_id+" · "+match.title+" · "+match.signals.map(x=>labels[x]||x).join("；")+(match.existing_document_id?"。更新该指南可使用原文档编号 "+match.existing_document_id:"")+(match.scope?"。适用范围："+match.scope:"");$("source-check-results").append(li);}
    }catch(error){$("source-check-status").textContent="核查未完成，不能据此判断来源尚未收录。";throw error;}
  }));
  $("candidate-form").addEventListener("submit",event=>{
    event.preventDefault(); run(async()=>{
      if(!preview) throw new Error("请先解析资料。"); status("正在生成待审候选并比较版本…");
      const result=await request(`/api/imports/${preview.preview_id}/candidate`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({doc_id:$("doc-id").value.trim(),title:$("title").value.trim(),source_url:$("source").value.trim(),page_date:$("date").value||null,confirmed:$("confirmed").checked,exclude_blocks:[...excluded]})});
      $("result").hidden=false; $("result-summary").textContent=`文档 ${result.changed_document} · ${result.section_count} 个章节 · ${result.diff.changes.length} 项差异。候选编号：${result.candidate_id}`;
      const removed=result.replacement?.removed_sections||[];
      const labels={materials:"材料",offline_materials:"线下材料",procedure:"流程",fees:"费用",processing_time:"时限",channels:"渠道",locations:"地点",eligibility:"条件",validity:"有效期",body:"正文",delivery:"领取方式",historical_note:"历史说明",consultation:"咨询",handling_method:"办理方式",endorsement_channels:"签注渠道",display:"电子证查看"};
      $("replacement-warning").hidden=!removed.length;
      $("replacement-warning").textContent=removed.length?"本次同编号更新将移除旧章节："+removed.map(s=>labels[s]||s).join("、")+"。请核对是否误传了部分文件；当前只是待审候选，活动知识库未改变。":"";
      $("result-detail").textContent=JSON.stringify({warnings:result.warnings,changes:result.diff.changes,review:result.status},null,2);
      status("候选已保存，等待审核；活动知识库未改变。"); $("result").scrollIntoView({behavior:"smooth"});
    });
  });
})();
