"""Bounded local parsing and draft preparation; no model calls or index writes."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import hashlib
import io
import json
import re
import socket
import ipaddress
import zipfile
import copy
from datetime import date
from pathlib import Path
from urllib.parse import urlparse,urljoin
from catalog import Catalog,atomic,digest,read
from document_risks import detect_risks

PARSER_VERSION='preview-v4'
PREPARER_VERSION='prepare-v3'
MAX_BYTES=12*1024*1024
MAX_TEXT=300000
KINDS={
    '办理条件':'eligibility','申请条件':'eligibility','办理材料':'materials','申请材料':'materials',
    '首次申领所需材料':'materials','需要什么材料':'materials','线下办理材料':'offline_materials',
    '办理费用':'fees','费用是多少':'fees','收费标准':'fees','办理时限':'processing_time',
    '多久能办好':'processing_time','领取时限':'processing_time','办理地点':'locations',
    '去哪儿办理':'channels','办理时间':'office_hours','办理流程':'procedure','有效期':'validity',
    '有效期多长':'validity','有效期是多长时间':'validity','领取方式':'delivery','办理依据':'legal_basis',
    '收费依据':'fee_basis','相关提示':'notes','提示':'notes','办理方式':'handling_method','签注方式':'endorsement_channels',
    '哪里可以咨询居住证(卡)业务':'consultation','怎么查看电子居住证':'display',
}

def official_url(url,network=False):
    parsed=urlparse(url)
    try: port=parsed.port
    except ValueError: raise ValueError('来源地址端口无效')
    if parsed.scheme!='https' or not (parsed.hostname or '').endswith('.gov.cn') or parsed.username or parsed.password or port not in (None,443):
        raise ValueError('请输入HTTPS政府网站地址，不支持账号口令和其他端口')
    if network:
        addresses=socket.getaddrinfo(parsed.hostname,443,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError('网站地址未解析为公网地址')
    return url

def fetch_page(url):
    import requests
    # Validate every redirect; do not bypass TLS or follow a login to another scheme.
    with requests.Session() as session:
        for _ in range(5):
            official_url(url,network=True)
            try:
                with session.get(url,allow_redirects=False,stream=True,timeout=(8,20),headers={'User-Agent':'BeijingGuidePilot/0.2'}) as response:
                    if response.status_code in (301,302,303,307,308):
                        url=urljoin(url,response.headers.get('Location',''))
                        continue
                    response.raise_for_status()
                    content_type=response.headers.get('Content-Type','').lower()
                    if 'html' not in content_type:
                        raise ValueError('网址返回的不是HTML网页；PDF、Word请下载后上传')
                    parts=[]; size=0
                    for part in response.iter_content(65536):
                        size+=len(part)
                        if size>MAX_BYTES: raise ValueError('网页超过12MB限制')
                        parts.append(part)
                    return b''.join(parts),url
            except requests.exceptions.SSLError:
                raise ValueError('网页HTTPS证书验证失败；未跳过验证，可保存原网页后上传') from None
            except requests.RequestException:
                raise ValueError('网页获取失败，请检查网络或保存原网页后上传') from None
    raise ValueError('网页重定向次数超过限制')

def parse_bytes(data,suffix):
    if not data or len(data)>MAX_BYTES: raise ValueError('文件不能为空，且不能超过12MB')
    blocks=[]; warnings=[]; title=''; markup_archive=False
    def add(text,location,kind='paragraph'):
        text=str(text).strip()
        if text:
            blocks.append(dict(block_id=len(blocks),kind=kind,text=text,location=location))
            if len(blocks)>6000: raise ValueError('解析块数量超过限制，请拆分文件')
    suffix=suffix.lower()
    if suffix in {'.html','.htm'}:
        from bs4 import BeautifulSoup,Tag,Comment
        soup=BeautifulSoup(data,'html.parser')
        markup_archive=bool(soup.find(attrs={'alt':lambda value: value and '已归档' in value}))
        title=soup.title.get_text(' ',strip=True) if soup.title else ''
        for node in soup(['script','style','noscript','nav','header','footer','aside','form']): node.decompose()
        main=soup.select_one('article, #mainText, #zoom, .TRS_Editor, .TRS_PreAppend, main')
        if main is None:
            main=soup.body or soup
            warnings.append('未识别稳定正文容器，使用页面正文回退；请检查导航和重复内容')
        for node in main.select('[hidden], [aria-hidden="true"]'): node.decompose()
        tags={'h1','h2','h3','h4','h5','h6','p','li','table'}
        positions={id(node):i for i,node in enumerate([main]+list(main.find_all(True)))}
        containers={'div','section','article','main','dl','dt','dd','blockquote','figure','figcaption','address'}
        def emit(node):
            i=positions[id(node)]
            if node.name=='table':
                for row_no,row in enumerate(node.find_all('tr')):
                    cells=[c.get_text(' ',strip=True) for c in row.find_all(['td','th'],recursive=False)]
                    if cells: add(' | '.join(cells),dict(html_block=i,table_row=row_no+1),'table_row')
                warnings.append('HTML表格按行保留；请检查合并单元格及表头对应关系')
            else:
                add(node.get_text('\n',strip=True),dict(html_block=i,tag=node.name),'heading' if node.name.startswith('h') else 'paragraph')
        def walk(container):
            # Preserve unwrapped text and inline runs between block elements.
            # Looking only for p/li used to silently omit div-only article text
            # as soon as an unrelated paragraph (e.g. a QR caption) was present.
            pending=[]; run=0
            def flush():
                nonlocal run
                if ''.join(pending).strip():
                    add(''.join(pending),dict(html_block=positions[id(container)],tag=container.name,text_run=run))
                    run+=1
                pending.clear()
            for child in container.children:
                if isinstance(child,Comment):continue
                if isinstance(child,Tag):
                    if child.name in tags:
                        flush();emit(child)
                    elif child.name in containers or child.find(list(tags|containers)):
                        flush();walk(child)
                    elif child.name=='br':pending.append('\n')
                    else:pending.append(child.get_text('',strip=False))
                else:pending.append(str(child))
            flush()
        walk(main)
        if not blocks:
            add(main.get_text('\n',strip=True),dict(html_block=0,tag=main.name))
            warnings.append('页面未识别段落结构，需检查阅读顺序')
        if main.find('img'): warnings.append('正文含图片，图片中的文字未执行OCR')
        warnings.append('网页解析不执行JavaScript，无法据此确认动态材料或归档标识的实际显示状态')
    elif suffix=='.pdf':
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data))
        if reader.is_encrypted: raise ValueError('不支持加密PDF，请先提供可读取版本')
        if len(reader.pages)>100: raise ValueError('PDF超过100页限制，请拆分')
        for page_no,page in enumerate(reader.pages,1):
            text=page.extract_text() or ''
            if len(text.strip())<20: warnings.append(f'PDF第{page_no}页文本很少或为空，可能需要OCR，未视作完整解析')
            for paragraph_no,paragraph in enumerate(text.splitlines(),1):
                add(paragraph,dict(page=page_no,page_line=paragraph_no))
        title=str((reader.metadata or {}).get('/Title',''))
        warnings.append('PDF使用文本层提取；多栏顺序、表格、图片、页眉页脚需对照原页检查，未执行OCR')
    elif suffix=='.docx':
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries=archive.infolist()
            if len(entries)>3000 or sum(e.file_size for e in entries)>40*1024*1024 or any(e.file_size>20*1024*1024 for e in entries):
                raise ValueError('Word解压后体积或条目超过限制')
            if any(e.filename.startswith('word/media/') for e in entries): warnings.append('Word含图片，图片中的文字未执行OCR')
            if any('footnote' in e.filename or 'header' in e.filename or 'footer' in e.filename for e in entries): warnings.append('Word页眉、页脚或脚注未加入正文，需核对遗漏')
        from docx import Document
        from docx.text.paragraph import Paragraph
        from docx.table import Table
        doc=Document(io.BytesIO(data))
        title=doc.core_properties.title or ''
        for position,child in enumerate(doc.element.body,1):
            if child.tag.endswith('}p'):
                paragraph=Paragraph(child,doc)
                style=paragraph.style.name if paragraph.style else ''
                add(paragraph.text,dict(word_block=position,style=style),'heading' if style.lower().startswith('heading') else 'paragraph')
            elif child.tag.endswith('}tbl'):
                table=Table(child,doc)
                for row_no,row in enumerate(table.rows,1):
                    add(' | '.join(cell.text.replace('\n',' / ') for cell in row.cells),dict(word_block=position,table_row=row_no),'table_row')
                warnings.append('Word表格按行保留；请检查合并单元格、表头和跨页关系')
        warnings.append('Word按正文块编号定位，不伪造未渲染文档的页码')
    elif suffix=='.txt':
        for line_no,line in enumerate(data.decode('utf-8-sig').splitlines(),1):
            match=re.match(r'^L(\d+): ?(.*)$',line)
            add(match[2] if match else line,dict(file_line=line_no,original_line=int(match[1]) if match else None))
        if any('已归档' in b['text'] or '您访问的链接' in b['text'] for b in blocks):
            warnings.append('检测到页面导航或归档提示，请在预览中排除非正文块；排除文字不代表已核实归档状态')
    else: raise ValueError('支持HTML、文字型PDF、DOCX和UTF-8文本；不支持旧版DOC')
    if sum(len(b['text']) for b in blocks)>MAX_TEXT: raise ValueError('提取文字超过30万字限制，请拆分资料')
    if not blocks: warnings.append('未提取到可读文本，不能生成候选；扫描件需另行OCR')
    risks=detect_risks(blocks,markup_archive,title)
    warnings.extend(r['message'] for r in risks)
    return dict(title=title[:300],blocks=blocks,warnings=list(dict.fromkeys(warnings)),parser_version=PARSER_VERSION,risk_findings=risks,
                character_count=sum(len(b['text']) for b in blocks),ocr_performed=False)

class ImportWorkspace:
    def __init__(self,root=ROOT):
        self.root=Path(root).resolve()
        self.home=self.root/'imports'

    def folder(self,identifier):
        if not re.fullmatch('[a-f0-9]{64}',identifier): raise ValueError('无效解析编号')
        return self.home/identifier

    def parse(self,data,filename,source_url=None):
        suffix=Path(filename).suffix.lower()
        result=parse_bytes(data,suffix)
        identifier=digest(data+suffix.encode()+PARSER_VERSION.encode()+(source_url or '').encode())
        folder=self.folder(identifier)
        folder.mkdir(parents=True,exist_ok=True)
        result.update(preview_id=identifier,source_sha256=digest(data),source_url=source_url,
                      filename=Path(filename.replace('\\','/')).name[:200],source_file='source'+suffix)
        # Existing previews are checked, never silently repaired after a modification.
        if (folder/'manifest.json').exists(): return self.load(identifier)
        (folder/result['source_file']).write_bytes(data)
        atomic(folder/'preview.json',result)
        atomic(folder/'manifest.json',dict(preview_sha256=digest((folder/'preview.json').read_bytes()),source_sha256=digest(data)))
        return result

    def load(self,identifier):
        folder=self.folder(identifier); manifest=read(folder/'manifest.json')
        if digest((folder/'preview.json').read_bytes())!=manifest['preview_sha256']: raise ValueError('解析预览已被修改，请重新解析原文件')
        result=read(folder/'preview.json')
        if not re.fullmatch(r'source\.(?:pdf|docx|html|htm|txt)',result['source_file']): raise ValueError('无效原始文件路径')
        if digest((folder/result['source_file']).read_bytes())!=manifest['source_sha256']: raise ValueError('保存的原始文件已被修改')
        return result

    def prepare(self,identifier,doc_id,title,source_url,confirmed=False,page_date=None,exclude_blocks=None):
        if not confirmed: raise ValueError('请先检查解析预览并确认生成待审候选')
        if not re.fullmatch('[A-Z0-9_]{1,16}',doc_id): raise ValueError('文档编号仅支持1至16位大写字母、数字和下划线')
        if not title.strip() or len(title)>300: raise ValueError('请填写不超过300字的标题')
        official_url(source_url)
        if page_date:
            try:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',page_date): raise ValueError()
                date.fromisoformat(page_date)
            except ValueError: raise ValueError('页面日期应为有效的YYYY-MM-DD，未知可留空') from None
        preview=self.load(identifier)
        if not preview['blocks']: raise ValueError('没有可导入文字；请先完成OCR或更换文件')
        risks=preview.get('risk_findings')
        if risks is None:
            markup_archive=False
            if preview['source_file'].endswith(('.html','.htm')):
                from bs4 import BeautifulSoup
                old_soup=BeautifulSoup((self.folder(identifier)/preview['source_file']).read_bytes(),'html.parser')
                markup_archive=bool(old_soup.find(attrs={'alt':lambda value:value and '已归档' in value}))
            risks=detect_risks(preview['blocks'],markup_archive,preview.get('title',''))
        # Recheck older previews with today's rules; exclusions cannot erase
        # source-level review cues. Preserve earlier archive/image findings.
        current_risks={r['code']:r for r in risks}
        for finding in detect_risks(preview['blocks'],title=preview.get('title','')):
            current_risks.setdefault(finding['code'],finding)
        risks=list(current_risks.values())
        exclude_blocks=sorted(set(exclude_blocks or []))
        if any(type(n)!=int or n<0 or n>=len(preview['blocks']) for n in exclude_blocks): raise ValueError('排除的段落编号无效')
        # Preserve every extracted nonempty line; positional provenance is saved separately.
        lines=[]; locations={}; grouped={}; current='body'; heading='正文（未识别业务标题）'
        for block in preview['blocks']:
            if block['block_id'] in exclude_blocks: continue
            for text in block['text'].splitlines():
                text=text.strip()
                if not text: continue
                number=len(lines); lines.append(text); locations[str(number)]=dict(block_id=block['block_id'],**block['location'])
                from build_dataset import clean
                label=re.sub(r'[：:？?\s]+$','',clean(text))
                matched=KINDS.get(label)
                if matched:
                    current,heading=matched,text
                    continue
                # Full field/value line remains exact evidence instead of being rewritten.
                inline=next(((key,kind) for key,kind in KINDS.items() if text.startswith(key+'：') or text.startswith(key+':')),None)
                if inline: current,heading=inline[1],inline[0]
                section=grouped.setdefault(current,dict(section_id=doc_id+':'+current,kind=current,heading=heading,evidence_lines=[]))
                section['evidence_lines'].append(number)
        if not grouped: raise ValueError('只有标题没有正文，无法生成候选')
        snapshot=''.join(f'L{i}: {text}\n' for i,text in enumerate(lines)).encode('utf-8')
        version='parsed-'+digest(snapshot)[:24]
        sections=list(grouped.values())
        from build_dataset import clean
        for section in sections:
            section['text']='\n'.join(clean(lines[n]) for n in section['evidence_lines'])
            if len(section['text'].encode('utf-8'))>15000: raise ValueError('单个业务章节过长，当前索引不支持；请先拆分或细化章节，未截断原文')
        # Different metadata creates a separate preparation directory rather than modifying an active candidate.
        key=digest(json.dumps([identifier,doc_id,title,source_url,page_date,exclude_blocks,PREPARER_VERSION,
                              digest((self.root/'run/active_index.json').read_bytes())],ensure_ascii=False).encode())
        folder=self.home/'prepared'/key
        folder.mkdir(parents=True,exist_ok=True)
        snapshot_path=folder/'snapshot.txt'
        snapshot_path.write_bytes(snapshot)
        atomic(folder/'locations.json',locations)
        doc=dict(doc_id=doc_id,matter_id='pilot:'+doc_id,official_matter_code=None,title=title.strip(),
                 region=dict(city='北京市',district=None),source_url=source_url,page_display_date=page_date,
                 snapshot_path=snapshot_path.relative_to(self.root).as_posix(),snapshot_sha256=digest(snapshot),
                 version_id=version,parser_version=preview['parser_version'],preparer_version=PREPARER_VERSION,acquisition_method='local_'+Path(preview['filename']).suffix[1:],
                 raw_html_available=preview['source_file'].endswith(('.html','.htm')),effective_status='unverified',
                 archive_status='unverified',review_state='draft',production_ready=False,
                 blockers=['parser_preview_requires_review','current_applicability_unverified','archive_visibility_unverified','materials_completeness_unverified'],
                 sections=sections,material_rules=[],import_preview_id=identifier,
                 provenance_path=(folder/'locations.json').relative_to(self.root).as_posix(),
                 provenance_sha256=digest((folder/'locations.json').read_bytes()),
                 raw_source_path=(self.folder(identifier)/preview['source_file']).relative_to(self.root).as_posix(),
                 raw_source_sha256=preview['source_sha256'],
                 parse_warnings=preview['warnings'])
        doc['excluded_block_ids']=exclude_blocks
        doc['blockers'].append('applicable_scope_unverified')
        doc['parse_risks']=risks
        doc['blockers'].extend(r['code'] for r in risks)
        chunks=[dict(chunk_id=doc_id+':'+s['kind']+':'+digest(snapshot)[:12],doc_id=doc_id,matter_id=doc['matter_id'],
                     version_id=version,source_url=source_url,title=title.strip(),city='北京市',section_kind=s['kind'],
                     heading=s['heading'],text=s['text'],evidence_lines=s['evidence_lines'],review_state='draft',production_ready=False) for s in sections]
        # Merge with current documents so updating one guide cannot accidentally drop all others.
        active=read(self.root/'run/active_index.json')
        catalog=Catalog(self.root)
        old_docs=read(catalog.local(active['documents_path']))
        previous=next((d for d in old_docs if d['doc_id']==doc_id),None)
        if previous:
            for field in ('matter_id','official_matter_code','region','hukou','operation','document_type'):
                if field in previous: doc[field]=copy.deepcopy(previous[field])
            for chunk in chunks:
                chunk['matter_id']=doc['matter_id']; chunk['city']=doc['region']['city']
        old_chunks=[json.loads(s) for s in catalog.local(active['sections_path']).read_text(encoding='utf-8').splitlines()]
        previous_kinds={s['kind'] for s in previous['sections']} if previous else set()
        new_kinds={s['kind'] for s in sections}
        replacement=dict(replaces_existing_document=previous is not None,
                         removed_sections=sorted(previous_kinds-new_kinds),
                         added_sections=sorted(new_kinds-previous_kinds))
        docs=[d for d in old_docs if d['doc_id']!=doc_id]+[doc]
        chunks=[c for c in old_chunks if c['doc_id']!=doc_id]+chunks
        atomic(folder/'documents.json',docs)
        (folder/'sections.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks),encoding='utf-8')
        candidate=catalog.import_bundle((folder/'documents.json').relative_to(self.root),(folder/'sections.jsonl').relative_to(self.root))
        return dict(candidate_id=candidate,changed_document=doc_id,section_count=len(sections),
                    replacement=replacement,
                    diff=catalog.compare(candidate),status=catalog.status(candidate),published=False,
                    warnings=list(dict.fromkeys(preview['warnings']+[r['message'] for r in risks]))+(['未识别全部业务标题，请检查正文分组'] if 'body' in grouped else [])+(['同编号更新会移除旧章节：'+', '.join(replacement['removed_sections'])+'。请检查是否误传了部分文件；候选尚未发布。'] if replacement['removed_sections'] else []))
