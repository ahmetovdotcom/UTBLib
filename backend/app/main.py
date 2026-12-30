import json, os, secrets
from pathlib import Path
from typing import Annotated, Literal
from fastapi import FastAPI, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select, update, delete, or_, text
from sqlalchemy.exc import IntegrityError
from .db import Session, DocumentType, Record, VocabularyEntry, MarcsqlSource, RecordCreation, AcquisitionLine, Copy
from .validation import validate_config, validate_marc, search_text
from .worksheet import definitions, default_config
from .vocabulary import add_entry, apply_vocabularies, normalized, backfill_automatic, collect_automatic
from .technical import populate, validate_coded
DATA=json.loads(Path(os.getenv('MARC_PATH','/data/marc21.json')).read_text())
DICTIONARY={f['tag']:f for f in DATA['fields']}
LOCAL_DICTIONARY=definitions(DICTIONARY)
app=FastAPI(title='Каталогизация и классификация',version='0.1.0')
from .security import auth, router as security_router, require
from .db import get_db as db
app.include_router(security_router)
from .public_catalog import router as public_catalog_router
app.include_router(public_catalog_router)
from .student_bridge import router as student_bridge_router
app.include_router(student_bridge_router)
from .visit_checkin import public_router as visit_checkin_router, make_staff_router as visit_qr_router
app.include_router(visit_checkin_router)
app.include_router(visit_qr_router(auth))
from .events import make_router as events_router
app.include_router(events_router(auth))
from .site_content import staff_router as site_staff_router, public_router as site_public_router
app.include_router(site_staff_router)
app.include_router(site_public_router)
from .catalog_files import router as catalog_files_router
app.include_router(catalog_files_router)
class Strict(BaseModel): model_config=ConfigDict(extra='forbid')
class VocabularyConfig(Strict):
    auto_add: bool=False
    allow_edit: bool=False
class ConfigField(Strict):
    repeatable: StrictBool|None=None
    subfield_repeatable: dict[str,StrictBool]=Field(default_factory=dict)
    vocabularies: dict[str,VocabularyConfig]=Field(default_factory=dict)
    tag: str=Field(pattern=r'^\d{3}$')
    label: str=''
    local: bool=False
    required: bool=False
    subfields: list[str]=Field(default_factory=list)
class TypeInput(Strict):
    name: str=Field(min_length=1,max_length=120)
    config: list[ConfigField]
class Subfield(Strict):
    code: str=Field(pattern=r'^[a-z0-9]$')
    value: str
class MarcField(Strict):
    tag: str=Field(pattern=r'^\d{3}$')
    value: str|None=None
    ind1: str|None=None
    ind2: str|None=None
    subfields: list[Subfield]|None=None
class Marc(Strict):
    leader: str
    fields: list[MarcField]
from uuid import UUID
from .acquisitions import InitialAcquisition, initial_body, register, digest, lock_request, make_router

class RecordInput(Strict):
    is_faculty_work: StrictBool=False
    use_first_page_cover: StrictBool=False
    digital_upload: UUID|None=None
    primary_specialty: str|None=None
    request_key: UUID|None=None
    initial_acquisition: InitialAcquisition|None=None
    type_id: int
    marc: Marc
    version: int|None=None
@app.get('/api/health')
def health(s=Depends(db)):
    s.execute(select(DocumentType.id).limit(1)); return {'status':'ok'}
@app.get('/api/dictionary',dependencies=[Depends(auth)])
def dictionary(): return {**DATA,'local_fields':list(LOCAL_DICTIONARY.values()),'default_config':default_config()}
@app.get('/api/types',dependencies=[Depends(auth)])
def types(s=Depends(db)):
    return [{'id':t.id,'name':t.name,'config':t.config} for t in s.scalars(select(DocumentType).order_by(DocumentType.id))]
def check_type(body):
    config=[c.model_dump() for c in body.config]
    errors=validate_config(config,DICTIONARY,LOCAL_DICTIONARY)
    if not body.name.strip(): errors.append('Name is empty')
    for c in config:
        spec=(LOCAL_DICTIONARY if c.get('local') else DICTIONARY).get(c['tag'],{})
        allowed={'_'} if int(c['tag'])<10 else {sf['code'] for sf in spec.get('subfields',[])}
        for code in c['vocabularies']:
            if code not in allowed: errors.append(c['tag']+': неизвестная строка справочника')
            if c['tag'] in ('000','001','005','008') or (c['tag']=='990' and c.get('local') and code in ('d','e','f')): errors.append(c['tag']+': служебное поле заполняется автоматически')
    if errors: raise HTTPException(422,errors)
    return config

BOOK_CLASSIFICATION_FIELDS = {('952', 'c'), ('245', 'b')}


def locked_book_vocabulary(t, tag, code):
    return t is not None and t.name == 'Книга' and (tag, code) in BOOK_CLASSIFICATION_FIELDS


def save_type(body,s,id=None):
    config=check_type(body)
    t=s.get(DocumentType,id) if id else DocumentType()
    if t is None: raise HTTPException(404,'Type not found')
    from .catalog_vocabularies import configure,seed_literature
    t.name=body.name.strip()
    config=configure(config) if not id else config
    for field in config:
        for tag, code in BOOK_CLASSIFICATION_FIELDS:
            if field['tag']==tag and locked_book_vocabulary(t,tag,code):
                field.setdefault('vocabularies', {})[code]={'auto_add':False,'allow_edit':(tag,code)==('245','b')}
    t.config=config
    s.add(t)
    try:
        if not id and any(c['tag']=='952' for c in config):
            s.flush();seed_literature(s,t)
        s.flush()
        backfill_automatic(s,t)
        s.commit()
    except IntegrityError: s.rollback(); raise HTTPException(409,'Type name already exists')
    return {'id':t.id,'name':t.name,'config':t.config}
@app.post('/api/types',dependencies=[Depends(auth)],status_code=201)
def create_type(body:TypeInput,s=Depends(db)): return save_type(body,s)
@app.put('/api/types/{id}',dependencies=[Depends(auth)])
def edit_type(id:int,body:TypeInput,s=Depends(db)): return save_type(body,s,id)
def output(r):
    from .specialties import primary
    from .catalog_files import file_info
    return {'is_faculty_work':r.is_faculty_work,'use_first_page_cover':r.use_first_page_cover,'electronic_file':file_info(r.digital_file), 'primary_specialty':primary(r.marc,r.primary_specialty),'id':r.id,'type_id':r.type_id,'version':r.version,'marc':r.marc}
@app.get('/api/records',dependencies=[Depends(auth)])
def records(q:str='',udc:str=Query('',max_length=150),type_id:int|None=None,offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),conditions:str=Query('',max_length=8000),match:Literal['all','any']='all',s=Depends(db)):
    stmt=select(Record)
    q=q.strip()
    if q:
        matching_copies=select(Copy.record_id).where(or_(
            Copy.inventory_number.icontains(q,autoescape=True),
            Copy.barcode.icontains(q,autoescape=True),
        ))
        stmt=stmt.where(or_(
            Record.search_text.contains(q.casefold(),autoescape=True),
            Record.id.in_(matching_copies),
        ))
    if type_id: stmt=stmt.where(Record.type_id==type_id)
    if udc.strip():
        # Match MARC 080$a only, before pagination; escape user wildcards.
        prefix=udc.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        if s.bind.dialect.name=='postgresql':
            clause="""EXISTS (SELECT 1 FROM jsonb_array_elements(records.marc->'fields') AS f,
                jsonb_array_elements(COALESCE(f->'subfields','[]'::jsonb)) AS sf
                WHERE f->>'tag'='080' AND sf->>'code'='a'
                AND ltrim(sf->>'value') LIKE :udc_prefix ESCAPE '\\')"""
        else:
            clause="""EXISTS (SELECT 1 FROM json_each(json_extract(records.marc,'$.fields')) AS f,
                json_each(json_extract(f.value,'$.subfields')) AS sf
                WHERE json_extract(f.value,'$.tag')='080' AND json_extract(sf.value,'$.code')='a'
                AND ltrim(json_extract(sf.value,'$.value')) LIKE :udc_prefix ESCAPE '\\')"""
        stmt=stmt.where(text(clause).bindparams(udc_prefix=prefix))
    from .catalog_search import parse_conditions, apply_conditions
    stmt=apply_conditions(stmt,parse_conditions(conditions,DICTIONARY,LOCAL_DICTIONARY),match,s)
    return [output(r) for r in s.scalars(stmt.order_by(Record.id.desc()).offset(offset).limit(limit))]
from .catalog_search import CatalogSearchInput
@app.post('/api/catalog-search/records',dependencies=[Depends(auth)])
def search_catalog(body:CatalogSearchInput,s=Depends(db)):
    # A body avoids request-line limits for multiple terms or long annotations.
    return records(q=body.q,udc=body.udc,type_id=body.type_id,offset=body.offset,limit=body.limit,
                   conditions=json.dumps([c.model_dump() for c in body.conditions]),match=body.match,s=s)

@app.get('/api/records/{id}',dependencies=[Depends(auth)])
def record(id:int,s=Depends(db)):
    r=s.get(Record,id)
    if r is None: raise HTTPException(404,'Record not found')
    return output(r)
def save_record(body,s,id=None,user=None):
    if id and (body.initial_acquisition or body.request_key):
        raise HTTPException(422,'Для новых экземпляров используйте «Добавить экземпляры»')
    request_hash=digest(body.model_dump(mode='json',exclude={k for k in ('primary_specialty','is_faculty_work','use_first_page_cover','digital_upload') if k not in body.model_fields_set}))
    if not id and body.request_key:
        lock_request(s,'record:',body.request_key)
        prior=s.get(RecordCreation,str(body.request_key))
        if prior:
            if prior.payload_hash!=request_hash: raise HTTPException(409,'Эта операция уже сохранена с другими данными')
            saved=s.get(Record,prior.record_id) if prior.record_id else None
            if saved is None: raise HTTPException(409,'Запись этой операции уже удалена; повтор не создаёт новую запись')
            return {**output(saved),'warnings':[]}
    creating=id is None
    t=s.get(DocumentType,body.type_id)
    if t is None: raise HTTPException(422,'Unknown document type')
    marc=body.marc.model_dump(exclude_none=True)
    previous=s.get(Record,id) if id else None
    if id and (previous is None or previous.version!=body.version):
        raise HTTPException(409,'Record changed or deleted; reload before saving')
    previous_marc=previous.marc if previous else None
    previous_type=previous.type_id if previous else None
    marc=populate(marc,t.config,t.name,previous_marc)
    from .specialties import primary, choices
    selected=body.primary_specialty if 'primary_specialty' in body.model_fields_set else (previous.primary_specialty if previous else None)
    if 'primary_specialty' in body.model_fields_set and selected and selected.strip() and selected.strip() not in choices(marc):
        raise HTTPException(422,'Основная специальность должна входить в поле «Специальность» (952$j)')
    selected=primary(marc,selected)
    from .statistics import comparable, record_activity
    meaningful=creating or previous_type!=t.id or comparable(marc)!=comparable(previous_marc) or selected!=primary(previous_marc,previous.primary_specialty)
    # 097$b belongs to the description; record_activity records the actual editor.
    effective={**DICTIONARY,**{c['tag']:LOCAL_DICTIONARY[c['tag']] for c in t.config if c.get('local') and c['tag'] in LOCAL_DICTIONARY}}
    errors,warnings=validate_marc(marc,t.config,effective,previous=previous_marc,descriptive_warnings=True)
    warnings+=validate_coded(marc,previous_marc)
    if errors: raise HTTPException(422,errors)
    if id:
        if body.version is None: raise HTTPException(422,'Version required')
        changed=s.execute(update(Record).where(Record.id==id,Record.version==body.version).values(type_id=t.id,marc=marc,search_text=search_text(marc),primary_specialty=selected,version=body.version+1))
        if changed.rowcount!=1: raise HTTPException(409,'Record changed or deleted; reload before saving')
    else:
        r=Record(type_id=t.id,marc=marc,search_text=search_text(marc),primary_specialty=selected); s.add(r); s.flush(); id=r.id
    from .catalog_files import save_publication
    meaningful=save_publication(s,s.get(Record,id),body,user) or meaningful
    # Description quality must not prevent saving. Preserve manual values without
    # adding them to a controlled vocabulary unless auto_add is enabled.
    vocab_errors,vocab_warnings=apply_vocabularies(s,t,marc,previous_marc,descriptive_warnings=True)
    if vocab_errors:
        s.rollback(); raise HTTPException(422,vocab_errors)
    warnings+=vocab_warnings
    if creating:
        receipt=initial_body(marc,id,body.request_key,body.initial_acquisition) if body.initial_acquisition else None
        if receipt: register(s,receipt)
        if body.request_key:
            s.add(RecordCreation(request_key=str(body.request_key),payload_hash=request_hash,record_id=id))
    if user is not None and meaningful: record_activity(s,user,id,marc,creating)
    s.commit(); return {**output(s.get(Record,id)),'warnings':warnings}
@app.post('/api/records',dependencies=[Depends(auth)],status_code=201)
def create_record(body:RecordInput,s=Depends(db),user=Depends(auth)):
    if body.initial_acquisition: require(user,"acquisitions.edit")
    return save_record(body,s,user=user)
@app.put('/api/records/{id}',dependencies=[Depends(auth)])
def edit_record(id:int,body:RecordInput,s=Depends(db),user=Depends(auth)): return save_record(body,s,id,user=user)

@app.delete('/api/records/{id}',dependencies=[Depends(auth)],status_code=204)
def delete_record(id:int,version:int=Query(ge=1),s=Depends(db)):
    if s.scalar(select(Record).where(Record.id==id).with_for_update()) is None: raise HTTPException(404,'Record not found')
    if s.scalar(select(AcquisitionLine.id).where(AcquisitionLine.record_id==id).limit(1)) is not None or s.scalar(select(Copy.id).where(Copy.record_id==id).limit(1)) is not None:
        raise HTTPException(409,'У записи есть поступления и экземпляры. Удаление запрещено для сохранения истории учёта.')
    result=s.execute(delete(Record).where(Record.id==id,Record.version==version))
    if result.rowcount!=1:
        s.rollback();raise HTTPException(409,'Record changed or deleted; reload before saving')
    s.commit()

from typing import Literal
from .gost import describe
class GostInput(Strict):
    marc: Marc
    kind: Literal['single','component']='single'
@app.post('/api/gost/preview',dependencies=[Depends(auth)])
def gost_preview(body:GostInput):
    return describe(body.marc.model_dump(exclude_none=True),body.kind)

@app.get('/api/records/{id}/description',dependencies=[Depends(auth)])
def record_description(id:int,s=Depends(db)):
    record=s.get(Record,id)
    if not record: raise HTTPException(404,'Запись не найдена')
    leader=record.marc.get('leader','')
    kind='component' if len(leader)>7 and leader[7] in ('a','b') else 'single'
    return {'id':record.id,'version':record.version,**describe(record.marc,kind)}

class VocabularyEntryInput(Strict):
    value: str=Field(min_length=1,max_length=1000)
    label: str=Field(default='',max_length=1000)
def entry_output(e): return {'id':e.id,'tag':e.tag,'code':e.code,'value':e.value,'label':e.label}
@app.get('/api/types/{id}/vocabulary',dependencies=[Depends(auth)])
def vocabulary(id:int,s=Depends(db)):
    if s.get(DocumentType,id) is None: raise HTTPException(404,'Type not found')
    from .catalog_vocabularies import employee_entries
    stored=[entry_output(e) for e in s.scalars(select(VocabularyEntry).where(VocabularyEntry.type_id==id).order_by(VocabularyEntry.value,VocabularyEntry.id)) if (e.tag,e.code)!=('097','b')]
    return stored+(employee_entries(s) if any(c['tag']=='097' for c in s.get(DocumentType,id).config) else [])
@app.post('/api/types/{id}/vocabulary/{tag}/{code}',dependencies=[Depends(auth)],status_code=201)
def create_entry(id:int,tag:str,code:str,body:VocabularyEntryInput,s=Depends(db)):
    t=s.get(DocumentType,id)
    if t is None: raise HTTPException(404,'Type not found')
    if locked_book_vocabulary(t,tag,code): raise HTTPException(422,'Справочник закрыт для изменений')
    if (tag,code)==('097','b'): raise HTTPException(422,'Список операторов формируется из пользователей системы')
    if not any(c['tag']==tag and code in c.get('vocabularies',{}) for c in t.config): raise HTTPException(422,'Сначала сохраните настройку справочника для этой строки')
    if not normalized(body.value): raise HTTPException(422,'Введите непустое значение')
    e=add_entry(s,id,tag,code,body.value,body.label);s.commit();return entry_output(e)
@app.delete('/api/types/{id}/vocabulary/{entry_id}',dependencies=[Depends(auth)],status_code=204)
def delete_entry(id:int,entry_id:int,s=Depends(db)):
    e=s.get(VocabularyEntry,entry_id)
    if e is None or e.type_id!=id: raise HTTPException(404,'Значение не найдено')
    if locked_book_vocabulary(s.get(DocumentType,id),e.tag,e.code): raise HTTPException(422,'Справочник закрыт для изменений')
    s.delete(e);s.commit()

from .marcsql import parse_item, fingerprint

class MarcsqlInput(Strict):
    source: str=Field(min_length=1,max_length=200)
    doc_id: int
    type_id: int
    rectype: str=Field(min_length=1,max_length=1)
    biblevel: str=Field(min_length=1,max_length=1)
    item: str=Field(min_length=1,max_length=2000000)
    preview: bool=True

@app.post('/api/import/marcsql',dependencies=[Depends(auth)])
def import_marcsql(body:MarcsqlInput,s=Depends(db)):
    t=s.get(DocumentType,body.type_id)
    if t is None: raise HTTPException(422,'Unknown document type')
    checksum=fingerprint(body.item,body.rectype,body.biblevel)
    previous=s.scalar(select(MarcsqlSource).where(MarcsqlSource.source==body.source,MarcsqlSource.doc_id==body.doc_id))
    if previous:
        if previous.checksum!=checksum:
            raise HTTPException(409,'Исходная запись изменилась: требуется ручное сравнение')
        return {'status':'skipped','record_id':previous.record_id,'doc_id':body.doc_id}
    try: marc,warnings=parse_item(body.item,body.rectype,body.biblevel)
    except ValueError as exc: raise HTTPException(422,str(exc))
    effective={**DICTIONARY,**{c['tag']:LOCAL_DICTIONARY[c['tag']] for c in t.config if c.get('local') and c['tag'] in LOCAL_DICTIONARY}}
    errors,notices=validate_marc(marc,t.config,effective)
    warnings += errors+notices
    # Legacy validation issues are reported, never "corrected" silently.
    # Do not call populate(): it would replace historical 005.
    if body.preview:
        return {'status':'preview','doc_id':body.doc_id,'marc':marc,'warnings':warnings}
    r=Record(type_id=t.id,marc=marc,search_text=search_text(marc))
    s.add(r);s.flush()
    collect_automatic(s,t,marc)
    s.add(MarcsqlSource(source=body.source,doc_id=body.doc_id,record_id=r.id,
                       item=body.item,rectype=body.rectype,biblevel=body.biblevel,checksum=checksum))
    try: s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409,'Одновременный импорт: повторите запрос')
    return {'status':'imported','record_id':r.id,'doc_id':body.doc_id,'warnings':warnings}

@app.get('/api/records/{id}/marcsql-source',dependencies=[Depends(auth)])
def marcsql_source(id:int,s=Depends(db)):
    original=s.scalar(select(MarcsqlSource).where(MarcsqlSource.record_id==id))
    if original is None: raise HTTPException(404,'Original not found')
    return {k:getattr(original,k) for k in ('source','doc_id','item','rectype','biblevel','checksum')}

app.include_router(make_router(auth,db))

from .stock_operations import make_router as stock_router
app.include_router(stock_router(auth,db))

from .marcsql_copies import make_router as marcsql_copies_router
app.include_router(marcsql_copies_router(auth,db))

from .isbn_lookup import router as isbn_router
app.include_router(isbn_router(auth))
from .book_photos import make_router as book_photos_router
app.include_router(book_photos_router(auth, db, DICTIONARY, LOCAL_DICTIONARY))
from .photo_transfer import make_router as photo_transfer_router
app.include_router(photo_transfer_router(auth, db))

from .ksu import make_router as ksu_router
app.include_router(ksu_router(auth,db))

from .statistics import make_router as statistics_router
app.include_router(statistics_router(auth,db))
from .attendance import make_router as attendance_router
app.include_router(attendance_router(auth,db))

from .settings_transfer import make_router as settings_router
app.include_router(settings_router(auth,db,TypeInput,check_type,DICTIONARY,LOCAL_DICTIONARY))

from .readers import make_router as readers_router
app.include_router(readers_router(auth,db))

@app.middleware('http')
async def reader_private_responses(request:Request,call_next):
    response=await call_next(request)
    if request.url.path.startswith(('/api/reports','/api/events','/api/readers','/api/visits','/api/check-in/','/api/statistics/attendance','/api/reader-branches','/api/circulation','/api/photo-transfer')):
        response.headers['Cache-Control']='private, no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
    return response

from .circulation import make_router as circulation_router
app.include_router(circulation_router(auth,db))

from .circulation_statistics import make_router as circulation_statistics_router
app.include_router(circulation_statistics_router(auth,db))

from .catalog_attention import make_router as attention_router
app.include_router(attention_router(auth,db,DICTIONARY,LOCAL_DICTIONARY))

from .catalog_terms import make_router as catalog_terms_router
app.include_router(catalog_terms_router(auth,db,DICTIONARY,LOCAL_DICTIONARY))

from .reports import make_router as reports_router
app.include_router(reports_router(auth,db,DICTIONARY,LOCAL_DICTIONARY))
