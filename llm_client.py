"""Read the existing course configuration; never copy API keys into this project."""
from runtime_paths import configure_runtime
configure_runtime()

import configparser
import json
import os
import re
from pathlib import Path
from settings import SETTINGS
from telemetry import span
from connections import llm_connection

COURSE_CONFIG = SETTINGS.course_config

class ModelResponseError(RuntimeError):
    pass

class JSONModelClient:
    def __init__(self, config_path=None):
        from openai import OpenAI
        try:connection=llm_connection(config_path)
        except ValueError as exc:raise ModelResponseError(str(exc)) from exc
        self.model=connection.model
        self.client = OpenAI(api_key=connection.api_key, base_url=connection.base_url, timeout=45, max_retries=0)

    def complete_json(self, system, payload, max_tokens=1600):
        with span('model',task='extraction' if 'message' in payload else 'generation' if 'sources' in payload else 'other',repair='previous_result' in payload,model=self.model) as event:
            return self._complete_json(system,payload,max_tokens,event)

    def _complete_json(self,system,payload,max_tokens,event):
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{'role':'system','content':system},
                      {'role':'user','content':json.dumps(payload,ensure_ascii=False)}],
            response_format={'type':'json_object'}, temperature=0,
            max_tokens=max_tokens,
        )
        usage=getattr(response,'usage',None)
        event['usage_available']=usage is not None
        for name in ['prompt_tokens','completion_tokens','total_tokens']:
            value=getattr(usage,name,None)
            event[name]=value if type(value) is int else None
        if not response.choices or response.choices[0].finish_reason == 'length':
            raise ModelResponseError('模型输出不完整，请重试或缩小问题范围。')
        text = response.choices[0].message.content or ''
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip())
        try:
            result = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ModelResponseError('模型没有返回有效的结构化结果。') from exc
        if not isinstance(result,dict):
            raise ModelResponseError('模型结果必须是JSON对象。')
        return result

if __name__ == '__main__':
    model = JSONModelClient()
    result = model.complete_json('只返回JSON对象 {"ok":true}。', {'check':'connection'},max_tokens=30)
    print(json.dumps({'model':model.model,'connection_ok':result.get('ok') is True},ensure_ascii=False))
