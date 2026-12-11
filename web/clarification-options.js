(function (root) {
  "use strict";
  const options = {
    channel: [["线上办理", "我准备线上办理"], ["窗口办理", "我准备到窗口线下办理"]],
    hukou: [["北京户籍", "申请人是北京市户籍"], ["外省市户籍", "申请人是外省市户籍"]],
    age_under16: [["未满16周岁", "申请人未满16周岁"], ["已满16周岁", "申请人已满16周岁"]],
    proxy: [["本人办理", "由申请人本人办理"], ["他人代办", "由他人代办"]],
    address_changed: [["地址未变", "居住地址没有变化"], ["地址有变化", "居住地址有变化"]],
    permit_valid: [["仍在有效期内", "居住证仍在有效期内"], ["已经过期", "居住证已经过期"]],
    rental_type: [["居民户房屋", "租住的是居民户房屋"], ["农村宅基地房屋", "租住的是农村宅基地房屋"]],
    initial_path: [["居住登记卡", "使用居住登记卡证明居住时间"], ["社保凭证", "使用社保凭证证明居住时间"], ["纳税凭证", "使用纳税凭证证明居住时间"], ["工作居住证", "使用工作居住证证明居住时间"]]
  };
  function getOptions(result) {
    if (!result || result.status !== "clarify" || typeof result.clarification_field !== "string" || !Object.hasOwn(options, result.clarification_field)) return [];
    return options[result.clarification_field].map(([label, message]) => ({label, message}));
  }
  const api = Object.freeze({getOptions});
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.BeijingClarificationOptions = api;
})(globalThis);
