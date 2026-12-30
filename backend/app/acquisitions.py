"""Acquisitions are posted once and immutable; copy metadata has a separate audit trail."""
import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select, func, text, delete, update
from sqlalchemy.exc import IntegrityError
from .db import Acquisition, AcquisitionLine, Copy, CopyHistory, CopyDeletion, Record, KsuEntry

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)

class InitialAcquisition(Strict):
    received_on: date
    currency: str=Field(default='KZT',pattern=r'^[A-Z]{3}$')
    note: str=Field(default='',max_length=4000)

class LineInput(Strict):
    record_id: int=Field(gt=0)
    quantity: int=Field(gt=0,le=10000,strict=True)
    unit_price: Decimal|None=Field(default=None,ge=0,max_digits=14,decimal_places=2)
    currency: str=Field(default='KZT',pattern=r'^[A-Z]{3}$')
    sigla: str=Field(default='',max_length=255)
    note: str=Field(default='',max_length=4000)

class AcquisitionInput(Strict):
    document_on: date|None=None
    request_key: UUID
    invoice: str=Field(default='',max_length=255)
    received_on: date
    source: str=Field(min_length=1,max_length=255)
    note: str=Field(default='',max_length=4000)
    lines: list[LineInput]=Field(min_length=1,max_length=100)
    @model_validator(mode='after')
    def bounded(self):
        if sum(l.quantity for l in self.lines)>10000: raise ValueError('Не более 10 000 экземпляров за одно поступление')
        return self

class CopyInput(Strict):
    unit_price: Decimal|None=Field(default=None,ge=0,max_digits=14,decimal_places=2)
    currency: str=Field(default='KZT',pattern=r'^[A-Z]{3}$')
    received_on: date|None=None
    source: str=Field(default='',max_length=255)
    invoice: str=Field(default='',max_length=255)
    ksu_entry_id: int|None=Field(default=None,gt=0)
    version: int=Field(ge=1)
    inventory_number: str=Field(min_length=1,max_length=100)
    barcode: str=Field(min_length=1,max_length=100)
    sigla: str=Field(default='',max_length=255)
    checked_on: date|None=None
    note: str=Field(default='',max_length=4000)
    @field_validator('checked_on')
    @classmethod
    def past_check(cls,v):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        if v and v>datetime.now(ZoneInfo('Asia/Almaty')).date(): raise ValueError('Дата проверки не может быть в будущем')
        return v


class ExistingCopyInput(Strict):
    invoice: str=Field(default='',max_length=255)
    ksu_entry_id: int|None=Field(default=None,gt=0)
    request_key: UUID
    inventory_number: str=Field(default='',max_length=100)
    barcode: str=Field(default='',max_length=100)
    sigla: str=Field(default='',max_length=255)
    unit_price: Decimal|None=Field(default=None,ge=0,max_digits=14,decimal_places=2)
    currency: str=Field(default='KZT',pattern=r'^[A-Z]{3}$')
    received_on: date|None=None
    source: str=Field(default='',max_length=255)
    checked_on: date|None=None
    note: str=Field(default='',max_length=4000)
    @field_validator('checked_on')
    @classmethod
    def past_check(cls,v): return CopyInput.past_check(v)


class CopyDeleteInput(Strict):
    request_key: UUID
    version: int=Field(ge=1)


def digest(body):
    return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def lock_request(s,namespace,key):
    # Transaction-scoped lock makes simultaneous network retries wait for the first commit.
    if s.bind.dialect.name=='postgresql':
        number=int.from_bytes(hashlib.sha256((namespace+str(key)).encode()).digest()[:8],signed=True)
        s.execute(text('SELECT pg_advisory_xact_lock(:key)'),{'key':number})

def single(marc,tag,code):
    values=[sf['value'].strip() for f in marc['fields'] if f['tag']==tag for sf in f.get('subfields',[]) if sf['code']==code and sf['value'].strip()]
    if len(values)>1: raise HTTPException(422,f'{tag}${code}: для первого поступления укажите одно значение')
    return values[0] if values else ''

def initial_body(marc,record_id,key,settings):
    qty=single(marc,'541','n')
    if not qty:
        if settings: raise HTTPException(422,'Укажите количество поступивших экземпляров в 541$n')
        return None
    if not re.fullmatch(r'[1-9][0-9]*',qty) or int(qty)>10000:
        raise HTTPException(422,'Количество поступивших экземпляров: целое число от 1 до 10 000, без «экз»')
    if not key or not settings: raise HTTPException(422,'Заполните дату первого поступления и ключ операции')
    price=single(marc,'541','h')
    parsed=None
    if price:
        value=re.sub(r'\s+','',price).replace(',','.')
        suffix='₸' if settings.currency=='KZT' else ''
        if suffix: value=value.removesuffix(suffix)
        value=value.removesuffix(settings.currency)
        if not re.fullmatch(r'\d+(?:\.\d{1,2})?',value):
            raise HTTPException(422,'Цена приобретения: укажите сумму с двумя знаками после запятой и выбранной валютой')
        parsed=Decimal(value)
    from pydantic import ValidationError
    try:
        return AcquisitionInput(request_key=key,invoice=single(marc,'990','c'),source=single(marc,'990','w'),
            received_on=settings.received_on,note=settings.note,lines=[LineInput(record_id=record_id,quantity=int(qty),
                unit_price=parsed,currency=settings.currency,sigla=single(marc,'090','f'))])
    except ValidationError:
        raise HTTPException(422,'Проверьте первое поступление: источник (990$w) обязателен, цена должна быть неотрицательной и не превышать 999999999999.99')

def register(s,body):
    payload=body.model_dump(mode='json')
    if payload.get('document_on') is None:payload.pop('document_on',None)
    key=str(body.request_key); hashed=digest(payload)
    lock_request(s,'acquisition:',key)
    old=s.scalar(select(Acquisition).where(Acquisition.request_key==key))
    if old:
        if old.payload_hash!=hashed: raise HTTPException(409,'Эта операция уже выполнена с другими данными. Откройте сохранённое поступление.')
        return old
    # Hold record locks until posting completes; a concurrent catalogue delete must not win.
    ids=sorted({line.record_id for line in body.lines})
    records={r.id:r for r in s.scalars(select(Record).where(Record.id.in_(ids)).order_by(Record.id).with_for_update())}
    if set(records)!=set(ids): raise HTTPException(422,'Одна из библиографических записей не найдена')
    receipt=Acquisition(request_key=key,payload_hash=hashed,invoice=body.invoice,source=body.source,
                        received_on=body.received_on,document_on=body.document_on,note=body.note)
    s.add(receipt);s.flush()
    from .ksu_auto import ensure_entry
    ksu=ensure_entry(s,receipt)
    for entry in body.lines:
        r=records[entry.record_id]
        title=' '.join(sf['value'] for f in r.marc['fields'] if f['tag']=='245' for sf in f.get('subfields',[]) if sf['code'] in ('a','b')) or 'Без заглавия'
        line=AcquisitionLine(acquisition_id=receipt.id,title_snapshot=title,**entry.model_dump())
        s.add(line);s.flush()
        for _ in range(entry.quantity):
            token=uuid4().hex
            s.add(Copy(line_id=line.id,inventory_number='INV-'+token,barcode='BC-'+token,sigla=line.sigla,note=line.note,
                ksu_entry_id=ksu.id,received_on=receipt.received_on,source=receipt.source,invoice=receipt.invoice))
    s.flush()
    return receipt

def money(value): return None if value is None else format(value,'.2f')

def receipt_output(s,receipt):
    lines=list(s.scalars(select(AcquisitionLine).where(AcquisitionLine.acquisition_id==receipt.id).order_by(AcquisitionLine.id)))
    totals={};unknown=0
    for line in lines:
        if line.unit_price is None: unknown+=line.quantity
        else: totals[line.currency]=totals.get(line.currency,Decimal(0))+line.unit_price*line.quantity
    return {'id':receipt.id,'status':receipt.status,'version':receipt.version,'invoice':receipt.invoice,'received_on':receipt.received_on,'source':receipt.source,
            'document_on':receipt.document_on,'note':receipt.note,'created_at':receipt.created_at,'quantity':sum(l.quantity for l in lines),
            'totals':{k:money(v) for k,v in totals.items()},'unpriced_count':unknown,
            'lines':[{'id':l.id,'record_id':l.record_id,'title':l.title_snapshot,'quantity':l.quantity,
                      'unit_price':money(l.unit_price),'currency':l.currency,'amount':money(None if l.unit_price is None else l.unit_price*l.quantity),
                      'sigla':l.sigla,'note':l.note} for l in lines]}

def copy_output(c,line=None,receipt=None):
    return {'id':c.id,'status':c.status,'version':c.version,'line_id':c.line_id,'record_id':line.record_id if line else c.record_id,
        'acquisition_id':receipt.id if receipt else None,'origin':'acquisition' if receipt else 'existing_fund',
        'inventory_number':c.inventory_number,'barcode':c.barcode,'sigla':c.sigla,'checked_on':c.checked_on,'note':c.note,
        'unit_price':money(line.unit_price if line else c.unit_price),'currency':line.currency if line else c.currency,
        'received_on':c.received_on,'source':c.source,'invoice':c.invoice or None,
        'ksu_entry_id':c.ksu_entry_id,'college_confirmed_at':c.college_confirmed_at}

def protected_copy_ids(s,ids):
    # Accounting history must not be cascaded away when correcting imported stock.
    from .db import Withdrawal
    from .circulation_models import Loan,Reservation,Incident,Fine
    columns=(Loan.copy_id,Reservation.assigned_copy_id,Incident.copy_id,Fine.copy_id,Withdrawal.copy_id)
    queries=[select(column).where(column.in_(ids)) for column in columns]
    return set(s.scalars(queries[0].union(*queries[1:]))) if ids else set()

def make_router(auth,db):
    router=APIRouter(prefix='/api',dependencies=[Depends(auth)])
    @router.post('/acquisitions')
    def create(body:AcquisitionInput,s=Depends(db)):
        receipt=register(s,body)
        try: s.commit()
        except IntegrityError:
            s.rollback();raise HTTPException(409,'Конфликт регистрации поступления. Повторите ту же операцию.')
        return receipt_output(s,receipt)

    @router.get('/acquisitions')
    def receipts(record_id:int|None=None,offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),s=Depends(db)):
        stmt=select(Acquisition)
        if record_id is not None: stmt=stmt.where(Acquisition.id.in_(select(AcquisitionLine.acquisition_id).where(AcquisitionLine.record_id==record_id)))
        return {'total':s.scalar(select(func.count()).select_from(stmt.subquery())),
                'items':[receipt_output(s,r) for r in s.scalars(stmt.order_by(Acquisition.id.desc()).offset(offset).limit(limit))]}

    @router.get('/acquisitions/summary')
    def summary(date_from:date|None=None,date_to:date|None=None,s=Depends(db)):
        if date_from and date_to and date_from>date_to: raise HTTPException(422,'Начальная дата позже конечной')
        stmt=select(AcquisitionLine).join(Acquisition).where(Acquisition.status=='posted',AcquisitionLine.quantity>0)
        if date_from: stmt=stmt.where(Acquisition.received_on>=date_from)
        if date_to: stmt=stmt.where(Acquisition.received_on<=date_to)
        rows=list(s.scalars(stmt));totals={};unknown=0
        for row in rows:
            if row.unit_price is None: unknown+=row.quantity
            else: totals[row.currency]=totals.get(row.currency,Decimal(0))+row.quantity*row.unit_price
        return {'acquisitions':len({r.acquisition_id for r in rows}),'titles':len({r.record_id for r in rows}),
                'quantity':sum(r.quantity for r in rows),'unpriced_count':unknown,'totals':{k:money(v) for k,v in totals.items()}}

    @router.get('/copies/ksu-options')
    def ksu_options(s=Depends(db)):
        from .ksu_data import entries_query, entry_output
        return {'items':[entry_output(e) for e in s.scalars(entries_query().order_by(KsuEntry.year.desc(),KsuEntry.number.desc()))]}

    @router.get('/copies/field-options')
    def copy_field_options(s=Depends(db)):
        # Read saved copies across the whole catalogue, including imported stock.
        # Fetch distinct values only; do not load copies or modify their spelling.
        return {name:sorted({v.strip() for v in s.scalars(select(column).distinct()) if v and v.strip()},
                            key=lambda v:(v.casefold(),v))
                for name,column in (('sigla',Copy.sigla),('source',Copy.source))}

    @router.post('/records/{id}/copies',status_code=201)
    def create_existing_copy(id:int,body:ExistingCopyInput,s=Depends(db)):
        key=str(body.request_key);hashed=digest({'record_id':id,**body.model_dump(mode='json',exclude={k for k in ('invoice','ksu_entry_id') if k not in body.model_fields_set})})
        lock_request(s,'existing-copy:',key)
        if s.scalar(select(CopyDeletion.copy_id).where(CopyDeletion.creation_request_key==key)) is not None:
            raise HTTPException(409,'Экземпляр из этой операции уже удалён. Для повторного добавления откройте новую форму создания.')
        old=s.scalar(select(Copy).where(Copy.request_key==key))
        if old:
            if old.payload_hash!=hashed: raise HTTPException(409,'Эта операция уже выполнена с другими данными')
            return copy_output(old)
        if s.scalar(select(Record).where(Record.id==id).with_for_update()) is None:
            raise HTTPException(404,'Запись не найдена')
        from .ksu_data import validate_entry
        validate_entry(s,body.ksu_entry_id)
        values=body.model_dump(exclude={'request_key'})
        token=uuid4().hex
        values['inventory_number']=values['inventory_number'] or 'INV-'+token
        values['barcode']=values['barcode'] or 'BC-'+token
        c=Copy(record_id=id,request_key=key,payload_hash=hashed,**values)
        s.add(c)
        try: s.commit()
        except IntegrityError:
            s.rollback();raise HTTPException(409,'Инвентарный номер или штрихкод уже используется')
        return copy_output(c)

    @router.post('/copies/{id}/confirm-college')
    def confirm_college(id:int,undo:bool=False,s=Depends(db)):
        from .security import WORKSPACE
        from .db import utcnow
        from .circulation_models import CopyCirculation
        if WORKSPACE!='college':
            raise HTTPException(404,'Действие доступно только в фонде колледжа')
        copy=s.scalar(select(Copy).where(Copy.id==id).with_for_update())
        if copy is None:
            raise HTTPException(404,'Экземпляр не найден')
        if copy.status!='active':
            raise HTTPException(409,'Подтвердить можно только действующий экземпляр')
        if undo and copy.college_confirmed_at:
            from .circulation_service import active_loan, active_reservation
            if active_loan(s,id) or active_reservation(s,id):
                raise HTTPException(409,'Экземпляр выдан или забронирован')
            before=jsonable_encoder(copy_output(copy))
            copy.college_confirmed_at=None
            copy.version+=1
            state=s.get(CopyCirculation,id,with_for_update=True)
            if state is None:
                s.add(CopyCirculation(copy_id=id,operation_state='processing'))
            elif state.operation_state=='normal':
                state.operation_state='processing'
                state.version+=1
            s.add(CopyHistory(copy_id=id,before=before,after=jsonable_encoder(copy_output(copy))))
            s.commit()
        if undo:
            return {'college_confirmed_at':None}
        if not copy.college_confirmed_at:
            before=jsonable_encoder(copy_output(copy))
            copy.college_confirmed_at=utcnow()
            copy.version+=1
            state=s.get(CopyCirculation,id,with_for_update=True)
            if state and state.operation_state=='processing':
                state.operation_state='normal'
                state.version+=1
            s.add(CopyHistory(copy_id=id,before=before,after=jsonable_encoder(copy_output(copy))))
            s.commit()
        return {'college_confirmed_at':copy.college_confirmed_at}

    @router.get('/records/{id}/copies')
    def copies(id:int,q:str='',offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),s=Depends(db),user=Depends(auth)):
        if s.get(Record,id) is None: raise HTTPException(404,'Запись не найдена')
        stmt=select(Copy,AcquisitionLine,Acquisition).outerjoin(AcquisitionLine,Copy.line_id==AcquisitionLine.id).outerjoin(Acquisition,AcquisitionLine.acquisition_id==Acquisition.id).where((AcquisitionLine.record_id==id)|(Copy.record_id==id))
        total=s.scalar(select(func.count()).select_from(stmt.subquery()))
        if q: stmt=stmt.where(Copy.inventory_number.contains(q,autoescape=True)|Copy.barcode.contains(q,autoescape=True))
        count=s.scalar(select(func.count()).select_from(stmt.subquery()))
        active=s.scalar(select(func.count()).select_from(select(Copy.id).where(((Copy.line_id.in_(select(AcquisitionLine.id).where(AcquisitionLine.record_id==id)))|(Copy.record_id==id)),Copy.status=='active').subquery()))
        from .circulation_models import Loan,Reservation,CopyCirculation
        from .circulation_service import copy_availability,detail,record_copies,ACTIVE_RESERVATIONS
        from .reader_models import Reader
        from .security import has
        rows=list(s.execute(stmt.order_by(Copy.id).offset(offset).limit(limit)))
        ids=[row[0].id for row in rows]
        protected=protected_copy_ids(s,ids)
        loans={l.copy_id:l for l in s.scalars(select(Loan).where(Loan.copy_id.in_(ids),Loan.closed_at.is_(None)))}
        reservations={r.assigned_copy_id:r for r in s.scalars(select(Reservation).where(Reservation.assigned_copy_id.in_(ids),Reservation.status.in_(ACTIVE_RESERVATIONS)))}
        details={d.copy_id:d for d in s.scalars(select(CopyCirculation).where(CopyCirculation.copy_id.in_(ids)))}
        can_view=any(has(user,p) for p in ('circulation.issue','circulation.return','circulation.view_any_history'))
        readers={r.id:r for r in s.scalars(select(Reader).where(Reader.id.in_([l.reader_id for l in loans.values()])))} if can_view else {}
        ksu_labels={e.id:f'{e.number}/{e.year}' for e in s.scalars(select(KsuEntry).where(KsuEntry.id.in_([c.ksu_entry_id for c,_,_ in rows if c.ksu_entry_id])))}
        items=[]
        for c,line,receipt in rows:
            loan=loans.get(c.id);reservation=reservations.get(c.id)
            state=copy_availability(c,details.get(c.id) or detail(s,c),loan,reservation)
            item={**copy_output(c,line,receipt),'ksu_number':ksu_labels.get(c.ksu_entry_id),'availability':state,'can_edit':c.status=='active' and not loan and not reservation,'loan':None}
            reason=('Экземпляр выдан или забронирован.' if loan or reservation else
                    'Есть история выдач, бронирований или списания. Полное удаление недоступно.' if c.id in protected else
                    'Экземпляр списан или недоступен для удаления.' if c.status not in ('active','cancelled') else '')
            item.update(can_delete=not reason,delete_block_reason=reason)
            if loan and can_view:
                borrower=readers[loan.reader_id]
                item['loan']={'id':loan.id,'reader_id':borrower.id,'reader_name':borrower.full_name,'ticket_number':borrower.ticket_number,'issued_at':loan.issued_at,'due_at':loan.due_at}
            items.append(item)
        on_loan=s.scalar(select(func.count()).select_from(Loan).where(Loan.copy_id.in_(record_copies(s,id).with_only_columns(Copy.id)),Loan.closed_at.is_(None)))
        return {'total':total,'active':active,'on_loan':on_loan,'matched':count,'items':items}


    @router.put('/copies/{id}')
    def edit_copy(id:int,body:CopyInput,s=Depends(db)):
        existing=s.get(Copy,id)
        if existing and existing.line_id:
            origin=s.get(AcquisitionLine,existing.line_id)
            s.scalar(select(Acquisition).where(Acquisition.id==origin.acquisition_id).with_for_update())
        c=s.scalar(select(Copy).where(Copy.id==id).with_for_update().execution_options(populate_existing=True))
        if c is None: raise HTTPException(404,'Экземпляр не найден')
        from .circulation_service import active_loan,active_reservation
        if active_loan(s,c.id) or active_reservation(s,c.id):raise HTTPException(409,'Экземпляр выдан или забронирован; реквизиты нельзя менять')
        if c.version!=body.version or c.status!='active': raise HTTPException(409,'Экземпляр изменён, списан или отменён. Обновите список.')
        from .ksu_data import validate_entry
        from .stock_operations import receipt_snapshot
        from .db import AcquisitionHistory
        line=s.get(AcquisitionLine,c.line_id) if c.line_id else None
        receipt=s.get(Acquisition,line.acquisition_id) if line else None
        before=jsonable_encoder(copy_output(c,line,receipt))
        values=body.model_dump(exclude={'version'},exclude_unset=True)
        if 'ksu_entry_id' in values:validate_entry(s,values['ksu_entry_id'])
        # A price correction affects this copy only. Split the receipt line to keep
        # receipt totals, subsequent corrections and the KSU amount in agreement.
        price=values.get('unit_price',line.unit_price if line else c.unit_price)
        currency=values.get('currency',line.currency if line else c.currency)
        receipt_before=None
        if line and (price!=line.unit_price or currency!=line.currency):
            receipt_before=receipt_snapshot(s,receipt)
            if line.quantity>1:
                line.quantity-=1
                replacement=AcquisitionLine(acquisition_id=line.acquisition_id,record_id=line.record_id,
                    title_snapshot=line.title_snapshot,quantity=1,unit_price=price,currency=currency,
                    sigla=c.sigla,note=line.note)
                s.add(replacement);s.flush();c.line_id=replacement.id;line=replacement
            else:
                line.unit_price=price;line.currency=currency
            receipt.version+=1
        for k,v in values.items():setattr(c,k,v)
        c.version+=1
        try:
            s.flush()
            after=jsonable_encoder(copy_output(c,line,receipt))
            s.add(CopyHistory(copy_id=id,before=before,after=after))
            if receipt_before is not None:
                s.add(AcquisitionHistory(acquisition_id=receipt.id,request_key=str(uuid4()),
                    payload_hash=digest(after),action='copy_price',reason=f'Исправление цены экземпляра №{c.id}',
                    before=receipt_before,after=receipt_snapshot(s,receipt)))
            s.commit()
        except IntegrityError:
            s.rollback();raise HTTPException(409,'Инвентарный номер или штрихкод уже используется')
        return copy_output(c,line,receipt)

    @router.delete('/copies/{id}')
    def delete_copy(id:int,body:CopyDeleteInput,s=Depends(db),user=Depends(auth)):
        from .db import AcquisitionHistory,MarcsqlCopySource
        from .stock_operations import receipt_snapshot
        from .circulation_service import active_loan,active_reservation
        from .circulation_models import CopyCirculation
        key=str(body.request_key)
        hashed=digest({'id':id,**body.model_dump(mode='json')})
        lock_request(s,'copy-delete:',key)
        deleted=s.scalar(select(CopyDeletion).where(CopyDeletion.request_key==key))
        if deleted:
            if deleted.payload_hash!=hashed:
                raise HTTPException(409,'Эта операция удаления уже выполнена с другими данными. Обновите список.')
            return deleted.result
        # A retry from the previous soft-delete UI must not turn into a hard delete.
        previous=s.scalar(select(CopyHistory).where(CopyHistory.copy_id==id,
            CopyHistory.after['delete_request_key'].as_string()==key))
        if previous:
            if previous.after['payload_hash']!=hashed:
                raise HTTPException(409,'Эта операция удаления уже выполнена с другими данными. Обновите список.')
            return previous.after

        # Keep the same receipt -> copy lock order as copy editing and stock operations.
        existing=s.get(Copy,id)
        if existing and existing.line_id:
            origin=s.get(AcquisitionLine,existing.line_id)
            s.scalar(select(Acquisition).where(Acquisition.id==origin.acquisition_id).with_for_update())
        c=s.scalar(select(Copy).where(Copy.id==id).with_for_update().execution_options(populate_existing=True))
        if c is None: raise HTTPException(404,'Экземпляр не найден')
        if active_loan(s,id) or active_reservation(s,id):
            raise HTTPException(409,'Экземпляр выдан или забронирован. Сначала оформите возврат или завершите бронь.')
        if c.version!=body.version or c.status not in ('active','cancelled'):
            raise HTTPException(409,'Экземпляр изменён, списан или уже удалён. Обновите список.')
        if protected_copy_ids(s,[id]):
            raise HTTPException(409,'Есть история выдач, бронирований или списания. Полное удаление недоступно: связанные учётные операции должны сохраниться.')
        line=s.get(AcquisitionLine,c.line_id) if c.line_id else None
        receipt=s.get(Acquisition,line.acquisition_id) if line else None
        affects_receipt=receipt is not None and c.status=='active'
        if affects_receipt and (receipt.status!='posted' or line.quantity<1):
            raise HTTPException(409,'Поступление изменено или отменено. Обновите список.')
        before=jsonable_encoder(copy_output(c,line,receipt))
        receipt_before=receipt_snapshot(s,receipt) if affects_receipt else None
        audit=[{'created_at':h.created_at,'before':h.before,'after':h.after} for h in
            s.scalars(select(CopyHistory).where(CopyHistory.copy_id==id).order_by(CopyHistory.id))]
        state=s.get(CopyCirculation,id)
        snapshot=jsonable_encoder({'copy':before,'history':audit,
            'circulation':{column.name:getattr(state,column.name) for column in CopyCirculation.__table__.columns} if state else None})
        after={**before,'status':'deleted','version':c.version+1,'action':'delete_permanently',
            'delete_request_key':key,'payload_hash':hashed,'actor_id':user.id}
        s.add(CopyDeletion(copy_id=id,request_key=key,payload_hash=hashed,
            creation_request_key=c.request_key,snapshot=snapshot,result=after))
        # Keep source tombstones to prevent a later MARCSQL import from recreating
        # the wrongly assigned copy. Neither tombstones nor audit reserve numbers.
        s.execute(update(MarcsqlCopySource).where(MarcsqlCopySource.copy_id==id).values(copy_id=None))
        s.execute(delete(CopyHistory).where(CopyHistory.copy_id==id))
        s.execute(delete(CopyCirculation).where(CopyCirculation.copy_id==id))
        s.delete(c)
        if affects_receipt:
            line.quantity-=1
            receipt.version+=1
            s.flush()
            if not s.scalar(select(func.sum(AcquisitionLine.quantity)).where(AcquisitionLine.acquisition_id==receipt.id)):
                receipt.status='cancelled'
        s.flush()
        if affects_receipt:
            s.add(AcquisitionHistory(acquisition_id=receipt.id,request_key=str(uuid4()),
                payload_hash=hashed,action='copy_delete',reason=f'Удаление экземпляра {c.inventory_number} (№{id})',
                before=receipt_before,after=receipt_snapshot(s,receipt)))
        s.commit()
        return after

    @router.get('/copies/{id}/history')
    def history(id:int,s=Depends(db)):
        if s.get(Copy,id) is None:
            deleted=s.get(CopyDeletion,id)
            if deleted:
                return deleted.snapshot['history']+[{'created_at':deleted.created_at,'before':deleted.snapshot['copy'],'after':deleted.result}]
            raise HTTPException(404,'Экземпляр не найден')
        return [{'created_at':h.created_at,'before':h.before,'after':h.after} for h in s.scalars(select(CopyHistory).where(CopyHistory.copy_id==id).order_by(CopyHistory.id))]
    return router
