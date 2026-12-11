"use strict";
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require(require.resolve('jsdom',{paths:[path.resolve(__dirname,'../../ui_test_tools')]}));
const preview={preview_id:'a'.repeat(64),filename:'test.txt',title:'测试指南',source_url:'https://www.beijing.gov.cn/test',warnings:[],character_count:4,blocks:[{block_id:0,text:'测试资料',kind:'paragraph',location:{file_line:1}}]};
async function wait(check){for(let i=0;i<80;i++){if(check())return;await new Promise(r=>setTimeout(r,5));}throw Error('UI not settled');}
async function setup(t,removed=[]){
 const dom=new JSDOM(fs.readFileSync(path.join(__dirname,'imports.html'),'utf8'),{url:'http://127.0.0.1:18091/imports',runScripts:'outside-only'});t.after(()=>dom.window.close());
 const w=dom.window,d=w.document,calls=[];let failed=false;
 w.HTMLElement.prototype.scrollIntoView=()=>{};
 w.fetch=async(url,options={})=>{
  calls.push(url);
  if(url.includes('/source-check'))return {ok:!failed,json:async()=>failed?{detail:'完整性检查失败'}:{checked_documents:17,checked_references:50,matched_records:1,source_url_checked:true,limitations:'相同URL不表示正文相同',matches:[{source_id:'TEST',title:'<img src=x onerror=alert(1)>',signals:['same_url'],existing_document_id:'TEST'}]}};
  if(url.endsWith('/candidate'))return {ok:true,json:async()=>({changed_document:'TEST',section_count:1,candidate_id:'candidate',diff:{changes:[]},status:{},warnings:[],replacement:{removed_sections:removed}})};
  return {ok:true,json:async()=>preview};
 };
 w.eval(fs.readFileSync(path.join(__dirname,'imports.js'),'utf8'));
 d.getElementById('parse-web').click();await wait(()=>!d.getElementById('parse-web').disabled);
 return {w,d,calls,fail:()=>{failed=true;}};
}
test('source hints escape titles and keep a same-URL update available',async t=>{
 const {w,d,calls}=await setup(t);d.getElementById('source-check').click();await wait(()=>!d.getElementById('source-check').disabled);
 assert.match(d.getElementById('source-check-results').textContent,/原文档编号 TEST/);
 assert.equal(d.querySelectorAll('#source-check-results img').length,0);
 assert.equal(d.getElementById('doc-id').value,'');
 d.getElementById('doc-id').value='TEST';d.getElementById('confirmed').checked=true;
 d.getElementById('candidate-form').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));
 await wait(()=>!d.getElementById('prepare').disabled);
 assert.ok(calls.some(x=>x.endsWith('/candidate')));
 assert.equal(d.getElementById('replacement-warning').hidden,true);
});
test('editing source clears previous match hints',async t=>{
 const {w,d}=await setup(t);d.getElementById('source-check').click();await wait(()=>!d.getElementById('source-check').disabled);
 d.getElementById('source').value='https://www.beijing.gov.cn/other';d.getElementById('source').dispatchEvent(new w.Event('input'));
 assert.equal(d.getElementById('source-check-results').children.length,0);
 assert.match(d.getElementById('source-check-status').textContent,/重新核查/);
});
test('failed recheck clears old matches and never claims an unregistered source',async t=>{
 const ui=await setup(t);ui.d.getElementById('source-check').click();await wait(()=>!ui.d.getElementById('source-check').disabled);
 ui.fail();ui.d.getElementById('source-check').click();await wait(()=>!ui.d.getElementById('source-check').disabled);
 assert.equal(ui.d.getElementById('source-check-results').children.length,0);
 assert.match(ui.d.getElementById('source-check-status').textContent,/核查未完成/);
});
test('removed chapters are visible outside collapsed details',async t=>{
 const {d,w}=await setup(t,['materials','processing_time']);
 d.getElementById('doc-id').value='TEST';d.getElementById('confirmed').checked=true;
 d.getElementById('candidate-form').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));
 await wait(()=>!d.getElementById('prepare').disabled);
 const warning=d.getElementById('replacement-warning');assert.equal(warning.hidden,false);
 assert.match(warning.textContent,/材料、时限/);
 assert.match(warning.textContent,/活动知识库未改变/);
 assert.equal(warning.closest('details'),null);
});
