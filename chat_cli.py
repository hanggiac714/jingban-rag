"""Interactive client for the local prototype; display answer and source links."""
from runtime_paths import configure_runtime
configure_runtime()

import argparse
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from settings import SETTINGS

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default=f'http://127.0.0.1:{SETTINGS.port}')
    args = parser.parse_args()
    session_id = None
    print('北京证件办事助手。输入 exit 退出；输入 /new 开始新会话。')
    while True:
        message = input('\n你：').strip()
        if message.lower()=='exit':
            break
        if message=='/new':
            session_id = None
            print('已开始新会话。')
            continue
        if not message:
            continue
        data = {'message':message}
        if session_id:
            data['session_id'] = session_id
        req = Request(args.url+'/api/chat',data=json.dumps(data).encode(),
                      headers={'Content-Type':'application/json'},method='POST')
        try:
            with urlopen(req,timeout=120) as response:
                result = json.load(response)
            session_id = result['session_id']
            print('\n助手：'+result['answer'])
            for source in result.get('sources',[]):
                number = source.get('citation_number',source['source_id'])
                print(f'[{number}] {source["title"]} {source["url"]}')
        except HTTPError as exc:
            try:
                error = json.loads(exc.read().decode('utf-8')).get('detail',{})
                if isinstance(error,dict):
                    session_id = error.get('session_id') or session_id
                    print('请求未完成：'+error.get('message','请检查本地服务或重试。'))
                else:
                    print('请求未完成：'+str(error))
            except (ValueError,UnicodeError):
                print('请求未完成，请检查本地服务或重试。')
        except Exception as exc:
            print('请求未完成：'+type(exc).__name__+'；请检查本地服务或重试。')

if __name__=='__main__':
    main()
