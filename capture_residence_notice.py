"""Save one public official HTML snapshot on D:, with bounded acquisition checks."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import hashlib,json
from urllib.parse import urlsplit
from catalog import atomic
import requests

def capture():
    url='https://gaj.beijing.gov.cn/xxfb/jwbd/202012/t20201231_2194617.html'
    with requests.Session() as client:
        client.trust_env=False
        response=client.get(url,timeout=40)
        if response.status_code!=200:
            atomic(ROOT/'review/residence_flow/evidence/ELECTRONIC2020_capture_failure.json',dict(url=url,checked_on='2026-10-28',status_code=response.status_code,raw_html_saved=False,production_ready=False))
            response.raise_for_status()
    if urlsplit(response.url).hostname!='gaj.beijing.gov.cn' or 'html' not in response.headers.get('Content-Type','').lower():raise ValueError('Unexpected official response')
    content=response.content
    text=content.decode('utf-8')
    if not all(t in text for t in ['北京市公安局','登记注册','业务类型','上传相关材料','线下核实','2021年1月1日']):raise ValueError('Missing original process text')
    folder=ROOT/'review/residence_flow/evidence'
    path=folder/'ELECTRONIC2020.html';path.write_bytes(content)
    metadata=dict(url=url,final_url=response.url,checked_on='2026-10-28',status_code=response.status_code,content_type=response.headers.get('Content-Type'),sha256=hashlib.sha256(content).hexdigest(),bytes=len(content),production_ready=False)
    atomic(folder/'ELECTRONIC2020_capture.json',metadata)
    print(dict(bytes=len(content),raw_html_saved=True,production_ready=False))

if __name__=='__main__':capture()
