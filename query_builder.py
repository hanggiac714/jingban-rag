"""Remove exact duplicate query parts while preserving distinct follow-up facts."""
def build_retrieval_query(matter_name,original_question,current_message):
    return ' '.join(dict.fromkeys(part.strip() for part in (matter_name,original_question,current_message) if isinstance(part,str) and part.strip()))
