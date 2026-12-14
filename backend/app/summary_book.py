from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from .catalog_languages import languages
from .db import AcquisitionLine, Copy, KsuEntry, Record, Withdrawal
from .ksu_auto import classify, rules, vals
from .ksu_data import entries_query, entry_output, member_query


def summary_book(session, year):
    start, end = date(year, 1, 1), date(year, 12, 31)
    entries = list(session.scalars(entries_query().where(KsuEntry.registered_on <= end)
                                  .order_by(KsuEntry.registered_on, KsuEntry.number)))
    withdrawals = list(session.scalars(select(Withdrawal).where(Withdrawal.withdrawn_on <= end)
                                       .order_by(Withdrawal.withdrawn_on, Withdrawal.act_number, Withdrawal.id)))
    withdrawn = {row.copy_id: row.withdrawn_on for row in withdrawals}
    entry_map = {entry.id: entry for entry in entries}
    mapping = rules(session)
    receipts, exits = defaultdict(list), defaultdict(list)
    metrics_by_record = {}
    copies = {}

    def item(copy, line, record):
        if record.id not in metrics_by_record:
            classification, _ = classify(record.marc, mapping)
            codes = languages(vals(record.marc, '041', 'a'))
            lang = {'kk': 'kaz', 'ru': 'rus', 'en': 'eng'}.get(codes[0], 'other') if len(codes) == 1 else ''
            if not codes:
                lang = {'kaz': 'kaz', 'rus': 'rus', 'foreign': 'other'}.get(classification['language'], '')
            sector = classification['sector']
            if vals(record.marc, '080', 'a') and all(x.startswith('2') for x in vals(record.marc, '080', 'a')):
                sector = '2'
            metrics_by_record[record.id] = classification['kind'], sector, lang, record.is_faculty_work
        return record.id, *metrics_by_record[record.id], line.unit_price if line else copy.unit_price, line.currency if line else copy.currency

    for copy, line, record in session.execute(member_query(entry_map)):
        value = item(copy, line, record)
        copies[copy.id] = (entry_map[copy.ksu_entry_id].registered_on, value)
        if copies[copy.id][0] >= start:
            receipts[copy.ksu_entry_id].append(value)

    # Include all documented withdrawals, including copies without an assigned receipt.
    for withdrawal, copy, line, record in session.execute(
        select(Withdrawal, Copy, AcquisitionLine, Record)
        .join(Copy, Copy.id == Withdrawal.copy_id)
        .outerjoin(AcquisitionLine, AcquisitionLine.id == Copy.line_id)
        .join(Record, Record.id == func.coalesce(Copy.record_id, AcquisitionLine.record_id))
        .where(Withdrawal.withdrawn_on.between(start, end))
        .order_by(Withdrawal.withdrawn_on, Withdrawal.act_number, Withdrawal.id)
    ):
        key = (withdrawal.withdrawn_on, withdrawal.act_number, withdrawal.reason)
        exits[key].append(item(copy, line, record))

    def metrics(items):
        counts, titles = defaultdict(int), defaultdict(set)
        amount = Decimal(0)
        for record, kind, sector, lang, faculty, price, currency in items:
            titles['titles'].add(record)
            counts['copies'] += 1
            if price is not None and currency == 'KZT':
                amount += price
            else:
                counts['unpriced'] += 1
            if kind:
                titles[kind+'_titles'].add(record)
                if lang:
                    counts[kind+'_'+(lang if lang in ('kaz','rus') else 'foreign')] += 1
            if sector:
                counts['sector_'+sector] += 1
            if lang:
                counts['language_'+lang] += 1
            if faculty:
                titles['faculty_titles'].add(record)
                counts['faculty_copies'] += 1
        return {**counts, **{key: len(ids) for key, ids in titles.items()}, 'amount': format(amount, '.2f')}

    def holdings(boundary, inclusive):
        return [value for copy_id, (received, value) in copies.items()
                if (received <= boundary if inclusive else received < boundary)
                and (copy_id not in withdrawn or (withdrawn[copy_id] > boundary if inclusive else withdrawn[copy_id] >= boundary))]

    return {
        'layouts': SUMMARY_LAYOUTS,
        'receipts': [{**entry_output(entry), **metrics(receipts[entry.id])} for entry in entries if entry.registered_on >= start],
        'withdrawals': [{'id': i, 'registered_on': day, 'label': act, 'source': reason, **metrics(items)}
                        for i, ((day, act, reason), items) in enumerate(exits.items())],
        'totals': [
            {'id': 'opening', 'label': 'На начало года', **metrics(holdings(start, False))},
            {'id': 'receipts', 'label': 'Поступило', **metrics(value for group in receipts.values() for value in group)},
            {'id': 'withdrawals', 'label': 'Выбыло', **metrics(value for group in exits.values() for value in group)},
            {'id': 'closing', 'label': 'На конец периода', **metrics(holdings(end, True))},
        ],
    }


MAIN_GROUPS = [
    ('Общий', [('titles','Названий'),('copies','Экземпляров'),('amount','Сумма, ₸')]),
    *((label, [(kind+'_'+key, name) for key,name in [
        ('titles','Названий'),('kaz','Каз. · экз.'),('rus','Рус. · экз.'),('foreign','Ин. · экз.')]])
      for kind,label in [('study','Учебная'),('science','Научная'),('fiction','Художественная')]),
]
CONTINUATION_GROUPS = [
    ('По отраслям (УДК)', [('sector_'+key, f'{name} ({key})') for key,name in [
        ('1','Философия, психология'),('2','Религия, теология'),('3','Общественные науки'),
        ('5','Математика и естественные науки'),('6','Прикладные науки'),('7','Искусство и спорт'),
        ('8','Филология и литература'),('9','География, биографии, история'),('0','Общий отдел')]]),
    ('По языкам · экз.', [('language_kaz','Казахский'),('language_rus','Русский'),
                         ('language_eng','Английский'),('language_other','Другие')]),
    ('Труды ППС', [('faculty_titles','Наименований'),('faculty_copies','Экземпляров')]),
]
SUMMARY_IDENTITIES = {
    'receipts': [('label','Номер КСУ'),('registered_on','Дата КСУ'),('source','Источник поступления')],
    'withdrawals': [('label','№ акта'),('registered_on','Дата выбытия'),('source','Причина списания')],
    'totals': [('label','Показатель')],
}
SUMMARY_LAYOUTS = {
    section+suffix: {'identity': identity, 'groups': [{'label': label,'cols': cols} for label,cols in groups]}
    for section,identity in SUMMARY_IDENTITIES.items()
    for suffix,groups in [('',MAIN_GROUPS),('-more',CONTINUATION_GROUPS)]
}


def summary_workbook(session, year, table):
    from .table_workbook import table_workbook
    layout=SUMMARY_LAYOUTS[table]
    identity=layout['identity']
    groups=layout['groups']
    keys=[key for key,_ in identity]+[key for group in groups for key,_ in group['cols']]

    def cell(row,key):
        if key=='registered_on':
            value=row.get(key)
            return value.strftime('%d.%m.%Y') if isinstance(value,date) else '.'.join(value.split('-')[::-1]) if value else '—'
        if key=='amount':
            return Decimal(row.get(key,'0'))
        return row.get(key) or ('—' if key in ('label','source') else 0)

    report=summary_book(session,year)
    rows=([cell(row,key) for key in keys] for row in report[table.removesuffix('-more')])
    return table_workbook(f'{table}-{year}.xlsx',[label for _,label in identity],
                          [(group['label'],[label for _,label in group['cols']]) for group in groups],rows)


def inventory_workbook(items):
    from .table_workbook import table_workbook
    statuses={'active':'В фонде','withdrawn':'Списан','cancelled':'Отменён'}

    def row(item):
        price=(item['price'] or '').split('.')
        return [
            item['registered_on'].strftime('%d.%m.%Y') if item['registered_on'] else '—',
            item['ksu_number'] or '—', item['inventory_number'],
            ' · '.join(filter(None,(item['author'],item['title']))),
            item['publication'] or '—', price[0]+' '+item['currency'] if price[0] else '—',
            price[1] if len(price)>1 else '—',
            item['checked_on'].strftime('%d.%m.%Y') if item['checked_on'] else '—',
            item['act_number'] or '—', item['note'] or '—', statuses.get(item['status'],item['status']),
        ]

    return table_workbook('Инвентарная книга.xlsx',
        ['Дата записи','№ записи в КСУБФ','Инвентарный номер','Автор и заглавие','Место и год издания'],
        [('Цена',['Целая часть','Дробная часть']),
         ('',['Отметка о проверке','№ акта выбытия','Примечание','Статус'])],
        map(row,items))
