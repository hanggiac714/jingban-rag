"""Conservative local assertion checks for literal fact repair."""
import re


def is_asserted(message, match):
    start, end = match.span()
    boundaries = list(re.finditer(r'[，,。；;！？!?\n]', message))
    left = max((m.end() for m in boundaries if m.end() <= start), default=0)
    right = min((m.start() for m in boundaries if m.start() >= end), default=len(message))
    clause = message[left:right]
    sentence_start = max((m.end() for m in re.finditer(r'[。；;！？!?\n]', message[:start])), default=0)
    # A conditional premise can govern later comma-separated clauses.
    if re.search(r'如果|假如|假设|要是', message[sentence_start:end]):
        return False
    if re.search(r'不确定|不知道|不清楚|不记得|可能|是否|是不是|能否|能不能|可以吗|可行吗|还是|或者|或是', clause):
        return False
    prefix = message[sentence_start:left].rstrip('，, ')
    if re.search(r'(?:不确定|不知道|不清楚|不记得|是否|是不是)$', prefix):
        return False
    if re.match(r'[吗么?？]|[，, ]*还是', message[end:]):
        return False
    return True


def explicit_self_age(message):
    """Recover a single literal age only for an explicit self application."""
    if not re.match(r'^我',message.strip()) or '本人' not in message:
        return None
    if re.search(r'孩子|儿子|女儿|父亲|母亲|爸爸|妈妈|姐姐|哥哥|弟弟|妹妹|妻子|丈夫|朋友|代办|陪同|替|帮|给',message):
        return None
    ages=list(re.finditer(r'(?<!\d)(\d{1,3})(?:周)?岁',message))
    if len(ages)!=1:return None
    age=ages[0]
    if not 0<int(age[1])<=120 or not is_asserted(message,age):return None
    if re.search(r'未满|不满|不到|不是|并非|不|没|未',message[max(0,age.start()-4):age.start()]):return None
    if re.match(r'以上|以下|左右',message[age.end():]):return None
    return {'value':int(age[1])<16,'evidence':age[0]}


def explicit_self_application(message):
    """An asserted self application, not merely a companion's presence."""
    if re.search(r'代办|监护|陪同|帮|替|给(?:孩子|女儿|儿子|父|母)|我和',message):
        return None
    match=re.search(r'本人(?:办理|操作|办|到[^，。；,;!?？]{0,18}(?:现场办|办理))|自己(?:办理|办)',message)
    if not match or not is_asserted(message,match):return None
    if re.search(r'不|没|未|非',message[max(0,match.start()-3):match.start()]):return None
    return {'value':False,'evidence':match[0]}
