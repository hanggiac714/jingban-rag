"use strict";
// Only regroup a fully reconstructable answer. Older or inconsistent payloads
// retain the original plain-text presentation without guessing topic labels.
(function (root) {
  const aliases = {offline_materials:"materials",office_reference:"channels",locations:"channels",endorsement_channels:"channels"};
  const labels = {materials:"材料清单",fees:"费用",processing_time:"办理时限",channels:"办理地点与渠道",procedure:"办理流程",eligibility:"办理条件",validity:"有效期",delivery:"领取方式",other:"其他说明",mixed:"综合说明"};
  const order = Object.keys(labels);
  function groupAnswer(result) {
    if (!result || !Array.isArray(result.evidence_items) || !result.evidence_items.length || !Array.isArray(result.sources) || typeof result.answer !== "string") return null;
    const sources = new Map(), numbers = new Set();
    for (const source of result.sources) {
      if (!source || typeof source.source_id !== "string" || sources.has(source.source_id) || !Number.isInteger(source.citation_number) || source.citation_number < 1 || numbers.has(source.citation_number)) return null;
      sources.set(source.source_id,source); numbers.add(source.citation_number);
    }
    const groups = new Map(), lines = [];
    for (const item of result.evidence_items) {
      if (!item || typeof item.text !== "string" || !item.text || !Array.isArray(item.evidence) || !item.evidence.length) return null;
      const topics = new Set(), citations = [];
      for (const ref of item.evidence) {
        if (!ref || typeof ref.source_id !== "string") return null;
        const source = sources.get(ref.source_id);
        if (!source || typeof ref.quote !== "string" || !ref.quote || typeof source.text !== "string" || !source.text.includes(ref.quote)) return null;
        const kind = aliases[source.section_kind] || source.section_kind;
        topics.add(Object.hasOwn(labels,kind) ? kind : "other");
        if (!citations.includes(source.citation_number)) citations.push(source.citation_number);
      }
      const key = topics.size === 1 ? [...topics][0] : "mixed";
      if (!groups.has(key)) groups.set(key,{key,label:labels[key],items:[]});
      groups.get(key).items.push({text:item.text,citations});
      lines.push("- "+item.text+" "+citations.map(n=>`[${n}]`).join(""));
    }
    const body = lines.join("\n");
    if (!result.answer.endsWith(body)) return null;
    return {intro:result.answer.slice(0,-body.length).trim(),groups:order.filter(key=>groups.has(key)).map(key=>groups.get(key))};
  }
  root.BeijingAnswerGroups = {groupAnswer};
  if (typeof module !== "undefined" && module.exports) module.exports = {groupAnswer};
})(globalThis);
