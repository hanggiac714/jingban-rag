"""Keep explicit exclusions of travel endorsements from becoming requests."""
import re

EXCLUSION=re.compile(
    r'(?:不问|不查|不咨询|不办|不是(?:要)?(?:问|查|办|办理)|'
    r'不要(?:介绍|查询|办理|说明|讲)|不需要(?:介绍|查询|办理|说明))'
    r'[^，,。；;！？!?]{0,12}?(?:签注|续签|签证|台湾通行证)')


def has_travel_request(message):
    def remove(match):
        # "不是不问签注" is a double negative, not an exclusion.
        if re.search(r'不是|并非',message[max(0,match.start()-3):match.start()]):
            return match[0]
        return ''
    remaining=EXCLUSION.sub(remove,message)
    return bool(re.search(r'签注|续签|签证|台湾',remaining))
