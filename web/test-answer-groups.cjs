"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {groupAnswer} = require("./answer-groups.js");
const root = path.resolve(__dirname,"..");
const source = (id,kind,n) => ({source_id:id,section_kind:kind,citation_number:n,text:`原文${id}`});
function result(items,sources,intro="待核验资料：\n") {
  const refs = new Map(sources.map(s=>[s.source_id,s]));
  const rows = items.map(item=>"- "+item.text+" "+[...new Set(item.evidence.map(r=>refs.get(r.source_id).citation_number))].map(n=>`[${n}]`).join(""));
  return {answer:intro+rows.join("\n"),evidence_items:items,sources};
}
const item = (text,...ids) => ({text,evidence:ids.map(id=>({source_id:id,quote:`原文${id}`}))});
let count=0;
function test(name,run) {run();count++;console.log("PASS",name);}
test("groups text without rewriting and retains introduction",()=>{
  const r=result([item("费用60元","F"),item("材料甲\n条件乙","M")],[source("F","fees",1),source("M","materials",2)]);
  const view=groupAnswer(r);assert.equal(view.intro,"待核验资料：");assert.deepEqual(view.groups.map(g=>g.key),["materials","fees"]);assert.equal(view.groups[0].items[0].text,"材料甲\n条件乙");
});
test("cross-topic evidence appears once",()=>{
  const r=result([item("综合说明","F","M","F")],[source("F","fees",1),source("M","materials",2)]);
  assert.deepEqual(groupAnswer(r).groups[0],{key:"mixed",label:"综合说明",items:[{text:"综合说明",citations:[1,2]}]});
});
test("office reference uses location category",()=>{
  const r=result([item("办公原文","O")],[source("O","office_reference",1)]);assert.equal(groupAnswer(r).groups[0].key,"channels");
});
test("unknown category is retained",()=>{
  assert.equal(groupAnswer(result([item("其他文字","X")],[source("X","future_kind",1)])).groups[0].key,"other");
});
test("legacy or changed answer falls back",()=>{
  assert.equal(groupAnswer({answer:"旧版本纯文本"}),null);
  const r=result([item("正文","A")],[source("A","materials",1)]);r.answer+="额外结论";assert.equal(groupAnswer(r),null);
});
test("bad binding or duplicate citations fall back",()=>{
  const r=result([item("正文","A")],[source("A","materials",1)]);r.evidence_items[0].evidence[0].quote="不在原文";assert.equal(groupAnswer(r),null);
  const bad=result([item("正文","A")],[source("A","materials",1),source("B","fees",1)]);assert.equal(groupAnswer(bad),null);
});
test("untrusted text remains literal",()=>{
  const text='<img src=x onerror="alert(1)">';const r=result([item(text,"A")],[source("A","materials",1)]);assert.equal(groupAnswer(r).groups[0].items[0].text,text);
});
test("real stored multi-topic answers preserve every item and citation",()=>{
  let checked=0;
  const reports=["evaluation/staff_materials_live.json","evaluation/answer_groups_live.json"].filter(file=>fs.existsSync(path.join(root,file)));
  for (const file of reports) for (const row of JSON.parse(fs.readFileSync(path.join(root,file),"utf8")).records) for (const r of row.responses) {
    if (!r.evidence_items?.length) continue;
    const view=groupAnswer(r);assert.ok(view,row.id);
    const actual=view.groups.flatMap(g=>g.items).map(i=>i.text).sort();
    assert.deepEqual(actual,r.evidence_items.map(i=>i.text).sort(),row.id);checked++;
  }
  assert.ok(checked>=10);
});
console.log(`${count} tests passed`);
