"""Durable local conversations in a separately owned MySQL database."""
import configparser
import hashlib
import json
import os
import re
import time
from contextlib import contextmanager
from dataclasses import asdict
from runtime_paths import ROOT
from settings import SETTINGS
from dialogue import Conversation
from connections import mysql_connection

OWNER='beijing-guide-pilot-v1'

class StorageConflict(RuntimeError):
    pass

class StorageUnavailable(RuntimeError):
    pass

def dump(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'))

def version_record(source):
    doc=str(source.get('doc_id') or source.get('source_id') or 'reference')
    version=str(source.get('version_id') or source.get('snapshot_sha256') or hashlib.sha256(
        dump({k:source.get(k) for k in ['title','url','text','snapshot_path']}).encode()).hexdigest())
    return doc,version

class MySQLRepository:
    def __init__(self,database=None):
        self.database=database or SETTINGS.mysql_database
        if not re.fullmatch(r'beijing_guide_[a-z0-9_]{1,40}',self.database):
            raise ValueError('MySQL数据库必须使用独立的beijing_guide_前缀')

    @contextmanager
    def connection(self,server_only=False):
        import pymysql
        connection=mysql_connection()
        try:
            conn=pymysql.connect(host=connection.host,port=connection.port,user=connection.user,password=connection.password,
                database=None if server_only else self.database,
                charset='utf8mb4',autocommit=False,connect_timeout=5,read_timeout=10,write_timeout=10,
                cursorclass=pymysql.cursors.DictCursor)
        except pymysql.MySQLError as exc:
            raise StorageUnavailable('MySQL连接未就绪') from exc
        try:
            yield conn
        finally:
            conn.close()

    def initialize(self):
        # Refuse to adopt an existing unrelated database, even if its name fits.
        with self.connection(server_only=True) as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s',(self.database,))
                exists=cursor.fetchone()
                if exists:
                    cursor.execute('SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s',(self.database,))
                    tables={row['TABLE_NAME'] for row in cursor.fetchall()}
                    if tables:
                        if 'project_metadata' not in tables:
                            raise StorageConflict('已有数据库未标注本项目所有权，停止迁移')
                        cursor.execute(f'SELECT value FROM `{self.database}`.project_metadata WHERE name=%s',('owner',))
                        row=cursor.fetchone()
                        if not row or row['value']!=OWNER:
                            raise StorageConflict('数据库所有权不匹配，停止迁移')
                        cursor.execute(f'SELECT value FROM `{self.database}`.project_metadata WHERE name=%s',('schema_version',))
                        version=cursor.fetchone()
                        if version and version['value']!='1':
                            raise StorageConflict('数据库版本与本次迁移不兼容，停止迁移')
                cursor.execute(f'CREATE DATABASE IF NOT EXISTS `{self.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
        with self.connection() as conn:
            with conn.cursor() as cursor:
                sql=(ROOT/'migrations/001_mysql.sql').read_text(encoding='utf-8')
                sql='\n'.join(line for line in sql.splitlines() if not line.lstrip().startswith('--'))
                statements=[statement for statement in sql.split(';') if statement.strip()]
                cursor.execute(statements[0])
                cursor.execute('INSERT INTO project_metadata(name,value) VALUES(%s,%s) ON DUPLICATE KEY UPDATE value=value',('owner',OWNER))
                conn.commit()
                for statement in statements[1:]: cursor.execute(statement)
                cursor.execute('INSERT INTO project_metadata(name,value) VALUES(%s,%s) ON DUPLICATE KEY UPDATE value=value',('schema_version','1'))
            conn.commit()
        self.check_ready()

    def check_ready(self):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT name,value FROM project_metadata WHERE name IN (%s,%s)',('owner','schema_version'))
                values={row['name']:row['value'] for row in cursor.fetchall()}
                if values!={'owner':OWNER,'schema_version':'1'}:
                    raise StorageConflict('本项目MySQL所有权或版本不匹配')
        return True

    def create_session(self,sid,now,ttl):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('INSERT INTO sessions(session_id,state_json,expires_at) VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE session_id=session_id',
                               (sid,dump(asdict(Conversation())),now+ttl))
            conn.commit()
        return self.load_session(sid,now)

    def load_session(self,sid,now):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT state_json,revision,expires_at FROM sessions WHERE session_id=%s AND expires_at>%s',(sid,now))
                row=cursor.fetchone()
        if not row: raise KeyError(sid)
        return Conversation(**json.loads(row['state_json'])),int(row['revision']),float(row['expires_at'])

    @staticmethod
    def _check_replay(row,sid,message):
        if row['session_id']!=sid or row['user_message']!=message:
            raise StorageConflict('同一请求编号不能用于不同会话或问题')
        return json.loads(row['result_json'])

    def cached_result(self,sid,request_id,message):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT session_id,user_message,result_json FROM turns WHERE request_id=%s',(request_id,))
                row=cursor.fetchone()
        return self._check_replay(row,sid,message) if row else None

    def saved_result(self,sid,request_id):
        """Read an existing result within an already validated live session."""
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT result_json FROM turns WHERE session_id=%s AND request_id=%s',(sid,request_id))
                row=cursor.fetchone()
        return json.loads(row['result_json']) if row else None

    @staticmethod
    def _register(cursor,source):
        doc,version=version_record(source)
        cursor.execute('INSERT INTO source_versions(doc_id,version_id,metadata_json) VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE version_id=version_id',
                       (doc,version,dump(source)))
        return doc,version

    def register_versions(self,sources):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                for source in sources: self._register(cursor,source)
            conn.commit()

    def save_turn(self,sid,revision,conversation,message,result,now,ttl):
        with self.connection() as conn:
            try:
                conn.begin()
                with conn.cursor() as cursor:
                    cursor.execute('SELECT revision,state_json,expires_at FROM sessions WHERE session_id=%s FOR UPDATE',(sid,))
                    current=cursor.fetchone()
                    if not current or current['expires_at']<=now: raise KeyError(sid)
                    cursor.execute('SELECT session_id,user_message,result_json FROM turns WHERE request_id=%s',(result['request_id'],))
                    previous=cursor.fetchone()
                    if previous:
                        replay=self._check_replay(previous,sid,message)
                        conn.rollback()
                        return replay,Conversation(**json.loads(current['state_json'])),int(current['revision'])
                    if int(current['revision'])!=revision:
                        raise StorageConflict('会话已有新变化，请重试本次问题')
                    cursor.execute('INSERT INTO turns(request_id,session_id,user_message,result_json) VALUES(%s,%s,%s,%s)',
                        (result['request_id'],sid,message,dump(result)))
                    for source in result.get('sources',[]):
                        doc,version=self._register(cursor,source)
                        cursor.execute('INSERT INTO turn_sources(request_id,doc_id,version_id,section_id) VALUES(%s,%s,%s,%s) ON DUPLICATE KEY UPDATE section_id=section_id',
                            (result['request_id'],doc,version,source.get('section_id') or 'reference'))
                    cursor.execute('UPDATE sessions SET state_json=%s,revision=revision+1,expires_at=%s WHERE session_id=%s',
                        (dump(asdict(conversation)),now+ttl,sid))
                    # MySQL JSON serialization can round a binary floating
                    # value differently. Return the stored canonical payload
                    # on the first response as well as every later replay.
                    cursor.execute('SELECT result_json FROM turns WHERE request_id=%s',(result['request_id'],))
                    canonical=json.loads(cursor.fetchone()['result_json'])
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        return canonical,conversation,revision+1

    def list_turns(self,sid,limit=100):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT t.user_message,t.result_json,f.rating,f.comment FROM turns t LEFT JOIN feedback f ON f.request_id=t.request_id WHERE t.session_id=%s ORDER BY t.created_at DESC,t.request_id DESC LIMIT %s',(sid,limit))
                rows=cursor.fetchall()
        return [dict(message=row['user_message'],response=json.loads(row['result_json']),
                     feedback=dict(rating=row['rating'],comment=row['comment']) if row['rating'] else None) for row in reversed(rows)]

    def save_feedback(self,sid,turn_id,rating,comment):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT request_id FROM turns WHERE request_id=%s AND session_id=%s',(turn_id,sid))
                if not cursor.fetchone(): raise KeyError(turn_id)
                cursor.execute('INSERT INTO feedback(request_id,rating,comment) VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE rating=VALUES(rating),comment=VALUES(comment)',(turn_id,rating,comment))
            conn.commit()

    def statistics(self):
        with self.connection() as conn:
            with conn.cursor() as cursor:
                result={}
                for table in ['sessions','turns','feedback','source_versions','turn_sources']:
                    cursor.execute('SELECT COUNT(*) AS count FROM '+table)
                    result[table]=cursor.fetchone()['count']
        return result

    def feedback_page(self,rating='unhelpful',offset=0,limit=20):
        if rating not in {'all','helpful','unhelpful'} or not 0<=offset<=10000 or not 1<=limit<=50:raise ValueError('Invalid feedback page')
        where='' if rating=='all' else ' WHERE f.rating=%s'
        params=() if rating=='all' else (rating,)
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT COUNT(*) AS total FROM feedback f'+where,params)
                total=cursor.fetchone()['total']
                cursor.execute('SELECT f.request_id,f.rating,f.comment,f.updated_at,t.user_message FROM feedback f JOIN turns t ON t.request_id=f.request_id'+where+' ORDER BY f.updated_at DESC,f.request_id DESC LIMIT %s OFFSET %s',params+(limit,offset))
                rows=cursor.fetchall()
        return dict(total=total,offset=offset,limit=limit,items=[dict(turn_id=r['request_id'],rating=r['rating'],comment=r['comment'],updated_at=r['updated_at'].isoformat(),question_preview=r['user_message'][:160]) for r in rows])

    def feedback_detail(self,turn_id):
        # Review stored turns even after the conversational session has expired;
        # never regenerate against current documents or read later turns.
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT f.rating,f.comment,f.updated_at,t.request_id,t.session_id,t.user_message,t.result_json,t.created_at FROM feedback f JOIN turns t ON t.request_id=f.request_id WHERE f.request_id=%s',(turn_id,))
                row=cursor.fetchone()
                if not row:raise KeyError(turn_id)
                cursor.execute('SELECT request_id,user_message,result_json FROM turns WHERE session_id=%s AND (created_at<%s OR (created_at=%s AND request_id<=%s)) ORDER BY created_at DESC,request_id DESC LIMIT 11',(row['session_id'],row['created_at'],row['created_at'],turn_id))
                context=cursor.fetchall()
        return dict(turn_id=turn_id,question=row['user_message'],response=json.loads(row['result_json']),feedback=dict(rating=row['rating'],comment=row['comment'],updated_at=row['updated_at'].isoformat()),context_truncated=len(context)>10,context=[dict(turn_id=r['request_id'],question=r['user_message'],response=json.loads(r['result_json'])) for r in reversed(context[:10])])

def initialize_project_storage():
    from live_retriever import LiveRetriever
    from supplemental_evidence import load_sources
    repository=MySQLRepository()
    repository.initialize()
    sources=[]
    for doc in LiveRetriever().documents.values():
        sources.append(dict(doc_id=doc['doc_id'],version_id=doc['version_id'],title=doc['title'],
            url=doc['source_url'],snapshot_path=doc['snapshot_path'],review_state=doc['review_state'],
            production_ready=doc['production_ready'],effective_status=doc['effective_status']))
    from runtime_paths import ROOT
    for source in load_sources()+load_sources(ROOT/'review/outbound')+load_sources(ROOT/'review/beijing_locations')+load_sources(ROOT/'review/hk_locations')+load_sources(ROOT/'review/outbound_materials')+load_sources(ROOT/'review/residence_flow')+load_sources(ROOT/'review/overseas'):
        sources.append(dict(doc_id=source['source_id'],version_id=source['snapshot_sha256'],title=source['title'],
            url=source['url'],snapshot_path=source['snapshot_path'],review_state=source['role'],
            scope=source['scope'],production_ready=False))
    repository.register_versions(sources)
    print(dump(dict(database=repository.database,schema_version=1,counts=repository.statistics())))
