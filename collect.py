"""Small, bounded official-page acquisition pilot. Not an ingest-to-production job."""
from runtime_paths import configure_runtime
configure_runtime()

import json, hashlib, time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse
from html.parser import HTMLParser
import re

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.links, self.meta, self.archive = [], [], {}, []
        self.skip = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'noscript'):
            self.skip += 1
        if tag == 'a' and a.get('href'):
            self.links.append(a['href'])
        if tag == 'meta' and a.get('name'):
            self.meta[a['name']] = a.get('content')
        if a.get('alt') == '已归档':
            self.archive.append(self.get_starttag_text())
    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript'):
            self.skip = max(0, self.skip-1)
    def handle_data(self, data):
        if not self.skip and data.strip():
            self.text.append(data.strip())

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'raw'
TEXT = ROOT / 'text'
RAW.mkdir(exist_ok=True)
TEXT.mkdir(exist_ok=True)
seeds = ['https://www.beijing.gov.cn/fuwu/bmfw/bmzt/jzz/', 'https://www.beijing.gov.cn/fuwu/bmfw/bmzt/sfz/']
seen = set()
records = []
queue = [(u, True) for u in seeds]
while queue:
    url, is_index = queue.pop(0)
    if url in seen:
        continue
    seen.add(url)
    rec = {'url': url, 'is_index': is_index, 'checked_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(), 'effective_status': 'unverified', 'production_ready': False}
    try:
        req = Request(url, headers={'User-Agent': 'BeijingGuideResearchPilot/0.1'})
        with urlopen(req, timeout=30) as resp:
            raw = resp.read()
            rec.update(http_status=resp.status, final_url=resp.url)
        name = hashlib.sha256(url.encode()).hexdigest()[:12]
        (RAW / (name + '.html')).write_bytes(raw)
        html = raw.decode('utf-8')
        soup = PageParser()
        soup.feed(html)
        title = re.search(r'<title[^>]*>(.*?)</title>', html, re.S|re.I)
        rec['title'] = title.group(1).strip() if title else ''
        rec['metadata'] = soup.meta
        rec['archive_elements'] = soup.archive
        if is_index:
            for href in soup.links:
                link = urljoin(url, href)
                if urlparse(link).netloc == 'www.beijing.gov.cn' and '/blzn/' in link and link.endswith('.html'):
                    queue.append((link, False))
        # Keep whole-page text for audit; not represented as a cleaned article.
        body = '\n'.join(soup.text)
        (TEXT / (name + '.txt')).write_text(body, encoding='utf-8')
        rec.update(raw_path='raw/'+name+'.html', text_path='text/'+name+'.txt', sha256=hashlib.sha256(raw).hexdigest(), text_chars=len(body), error=None)
    except Exception as e:
        rec['error'] = str(e)
    records.append(rec)
    print(json.dumps({k: rec.get(k) for k in ['title','url','http_status','error']}, ensure_ascii=False), flush=True)
    time.sleep(0.7)
(ROOT / 'manifest.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
print('Saved',len(records),'records')
