"use strict";
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {JSDOM}=require(require.resolve('jsdom',{paths:[path.resolve(__dirname,'../../ui_test_tools')]}));
const fixture=()=>({loaded_documents:17,consultable_documents:17,published_documents:0,data_mode:'draft',restart_required:false,limitations:[],documents:[],supplemental:{records:2,office_records:1,mode:'development_registry',description:'记录不等于完整指南',sources:[
 {title:'门头沟港澳参考',district:'门头沟区',scope:'仅办公参考',status:'办公参考，待核验',source_url:'https://banshi.beijing.gov.cn/fixture',checked_on:'2026-10-30'},
 {title:'<img src=x onerror=alert(1)>',scope:'历史资料',status:'历史排除项，不作为现行依据',source_url:'javascript:alert(1)'}]}});
async function settle(check){for(let i=0;i<60;i++){if(check())return;await new Promise(r=>setTimeout(r,5));}throw Error('UI did not settle');}
async function setup(t,data){
 const dom=new JSDOM(fs.readFileSync(path.join(__dirname,'knowledge.html'),'utf8'),{url:'http://127.0.0.1:18091/knowledge',runScripts:'outside-only'});t.after(()=>dom.window.close());
 const w=dom.window;let fail=false;
 w.fetch=async()=>({ok:!fail,json:async()=>data});
 w.eval(fs.readFileSync(path.join(__dirname,'knowledge.js'),'utf8'));
 await settle(()=>!w.document.getElementById('refresh').disabled);
 return {w,d:w.document,fail:()=>{fail=true;}};
}
test('supplementary records stay separate and show exact district filtering',async t=>{
 const {d,w}=await setup(t,fixture());
 assert.equal(d.querySelectorAll('#overview .metric').length,3);
 assert.match(d.getElementById('supplemental-summary').textContent,/2 条记录/);
 assert.equal(d.querySelectorAll('#supplemental-documents article').length,2);
 const input=d.getElementById('supplemental-search');input.value='门头沟';input.dispatchEvent(new w.Event('input'));
 assert.equal(d.querySelectorAll('#supplemental-documents article').length,1);
 assert.match(d.getElementById('supplemental-count').textContent,/1 \/ 2/);
 input.value='不存在';input.dispatchEvent(new w.Event('input'));
 assert.equal(d.querySelectorAll('#supplemental-documents article').length,0);
});
test('source text is escaped, unsafe links omitted, historical labels retained',async t=>{
 const {d}=await setup(t,fixture());
 assert.equal(d.querySelectorAll('#supplemental-documents img').length,0);
 assert.equal(d.querySelectorAll('#supplemental-documents a').length,1);
 assert.match(d.getElementById('supplemental-documents').textContent,/历史排除/);
});
test('refresh failure clears previous records and counts',async t=>{
 const ui=await setup(t,fixture());ui.fail();ui.d.getElementById('refresh').click();
 await settle(()=>!ui.d.getElementById('refresh').disabled);
 assert.equal(ui.d.getElementById('supplemental-section').hidden,true);
 assert.equal(ui.d.getElementById('supplemental-documents').children.length,0);
 assert.equal(ui.d.getElementById('overview').hidden,true);
});
test('published mode does not display development records',async t=>{
 const data=fixture();data.data_mode='published';data.supplemental={mode:'not_exposed_in_published_mode',records:0,office_records:0,sources:[]};
 const {d}=await setup(t,data);
 assert.match(d.getElementById('supplemental-summary').textContent,/未开放开发补充参考/);
 assert.equal(d.getElementById('supplemental-documents').children.length,0);
});
test('real exported offline snapshot renders all records and filters Mentougou HK source',async t=>{
 const filename=path.resolve(__dirname,'../evaluation/knowledge_supplemental_v1/preview.html');
 const dom=new JSDOM(fs.readFileSync(filename,'utf8'),{url:'file:///'+filename.replaceAll('\\','/'),runScripts:'outside-only'});t.after(()=>dom.window.close());
 const w=dom.window,d=w.document;
 for(const script of d.querySelectorAll('script:not([src]):not([type="application/json"])'))w.eval(script.textContent);
 w.eval(fs.readFileSync(path.join(__dirname,'knowledge.js'),'utf8'));
 await settle(()=>!d.getElementById('refresh').disabled);
 assert.match(d.querySelector('.notice').textContent,/离线资料快照/);
 assert.equal(d.querySelectorAll('#supplemental-documents article').length,50);
 assert.match(d.getElementById('supplemental-summary').textContent,/办公参考 22/);
 const search=d.getElementById('supplemental-search');search.value='门头沟区往来港澳';search.dispatchEvent(new w.Event('input'));
 assert.equal(d.querySelectorAll('#supplemental-documents article').length,1);
 assert.match(d.querySelector('#supplemental-documents a').href,/3db196db-180d-474f-9f01-8542a1eae9a8/);
});
