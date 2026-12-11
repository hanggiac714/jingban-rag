"""Narrow explicit certificate boundaries; mentions as evidence remain allowed."""
import re

WORK_ACTION=re.compile(
    r'(?:申请|申领|办理|续签|续期|换领|补领|注销)[《“]?(?:北京市)?工作居住证'
    r'|工作居住证[》”]?(?:的)?(?:怎么|如何|需要|要|能否|是否可以)?'
    r'(?:续签|续期|到期|申请|申领|办理|换领|补领|注销|地址变更|信息变更|办理流程|申请材料|什么材料|收费|费用)')
OTHER_NAME=r'(?:上海|广东|深圳|广州|杭州|天津|重庆|成都|武汉|南京|苏州|厦门|福州|济南|青岛|长沙|郑州)(?:市|省)?居住证'
OTHER_PERMIT=re.compile(r'(?:办理|申请|申领|签注|续签)[《“]?'+OTHER_NAME+r'|'+OTHER_NAME+
                        r'[》”]?(?:的)?(?:怎么|如何|网上|线上|线下|办理|申请|申领|签注|续签|地址变更|需要|材料|费用|流程|有效期|多少钱)')
NEGATED=re.compile(r'(?:不是|并非|不要|不想|不需要|无需|不用)(?:要|问|咨询|办|办理|申请|申领)?$|(?:不|没)$')


def residence_scope_message(message):
    # Only explicit named certificate/action phrases. A city in someone's
    # hukou/history or a work permit used as supporting evidence is insufficient.
    compact=re.sub(r'\s+','',message)
    for clause in re.split(r'[，,。；;！？!?\n]',compact):
        for pattern in (WORK_ACTION,OTHER_PERMIT):
            for match in pattern.finditer(clause):
                if NEGATED.search(clause[:match.start()]):
                    continue
                if pattern is WORK_ACTION:
                    return '工作居住证的申请、续签或变更尚未收录，不能套用普通北京市居住证资料。如果要咨询普通居住证，请重新说明办理城市和具体事项。'
                return '目前收录的是北京普通居住证资料，不能套用到你提到的其他城市居住证。若要咨询北京业务，请重新说明办理城市和具体事项。'
    return None
