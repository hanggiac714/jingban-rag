"""Keep the existing single-applicant state from merging explicit people."""
import re

PROMPT='目前一次按一位申请人的条件查询。请先说明这次查谁，并只描述这一位的办理城市、事项和情况；其他人的条件不会沿用。另一位可另开新会话。'
ROLES=r'我自己|我本人|本人|我姐|我哥|我父亲|我母亲|我妻子|我丈夫|姐姐|哥哥|弟弟|妹妹|父亲|母亲|妻子|丈夫|孩子|儿子|女儿|他|她|我'

def multiple_applicants(message):
    text=message.strip()
    if re.search(r'一个(?:是|给|为)?(?:我姐|我哥|姐姐|哥哥|父亲|母亲|孩子|我)(?:的)?[，,。；;\s].{0,100}另一个',text):return True
    if re.search(r'(?:我|我们)(?:和|跟|与).{0,12}(?:姐|哥|弟弟|妹妹|父亲|母亲|妻子|丈夫|孩子|朋友).{0,35}(?:(?:分别|各自)(?:要|想)?(?:办|申请|补|换|申领)|各办|都(?:要|想)?(?:在北京(?:市)?)?(?:首次|初次|第一次)?(?:办|申请|申领))',text):return True
    if re.search(r'(?:两|2)(?:个人|位申请人|位).{0,25}(?:(?:分别|各自)(?:要|想)?(?:办|申请)|都(?:要|想)?(?:在北京(?:市)?)?(?:首次|初次|第一次)?(?:办|申请|申领)|办理|申请)',text) and not re.search(r'陪同|陪孩子|陪着',text):return True
    return False

def person_switch(message):
    text=message.strip(' 。！？!?')
    if re.search(r'换个人(?:来|帮忙)?(?:陪同|代办)',text):return False
    if re.search(r'(?<!不)(?<!没)(?:换个人|换一位申请人|另一个申请人)',text):return True
    return bool(re.fullmatch(r'那(?:我)?(?:姐姐?|哥哥?|弟弟|妹妹|父亲|母亲|妻子|丈夫|孩子|儿子|女儿)呢',text))

def single_person_reply(message):
    text=message.strip(' 。！？!?')
    if text in {'是的','好的','继续','都要','一起','两个都查','分别查','按刚才说的'}:return False
    if re.match(r'^(?:那)?(?:先|这次)(?:查|办|看|咨询|处理|给|问).+',text):return True
    return bool(re.match(r'^(?:'+ROLES+r')(?:[，,、\s]|$)',text)) or bool(re.search(r'(?:'+ROLES+r').{0,20}(?:居住证|身份证|护照|港澳通行证)',text))

def reset_person(state):
    state.facts={};state.topics=[];state.material_focus='all';state.pending_slot=None;state.last_question='';state.history=[]

def applicant_boundary(state,message):
    if multiple_applicants(message) or person_switch(message):
        reset_person(state);state.pending_slot='applicant';return PROMPT
    if state.pending_slot=='applicant':
        if not single_person_reply(message):return PROMPT
        reset_person(state)
    return None
