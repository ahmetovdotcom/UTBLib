"""Replace and close book vocabularies from the approved classification."""
import hashlib
import unicodedata

from alembic import op
import sqlalchemy as sa

revision = '0030_book_classification'
down_revision = '0029_literature_type_vocab'
branch_labels = None
depends_on = None

VALUES = {
    ('952', 'c'): (
        'Научная',
        'Учебная',
        'Учебно-методическая',
        'Научно-популярная',
        'Справочная',
        'Информационная',
        'Официально-документальная',
        'Научно-практическая',
        'Производственно-практическая',
        'Художественная',
    ),
    ('245', 'b'): (
        'Монография',
        'Сборник научных трудов',
        'Диссертация',
        'Автореферат диссертации',
        'Научная статья',
        'Материалы конференции',
        'Научный доклад',
        'Учебник',
        'Учебное пособие',
        'Учебно-наглядное пособие',
        'Практикум',
        'Хрестоматия',
        'Рабочая тетрадь',
        'Методическое пособие',
        'Методические рекомендации',
        'Методическое руководство',
        'Учебно-методическое пособие',
        'Методические указания',
        'Программа учебной дисциплины',
        'Научно-популярная книга',
        'Научно-популярная статья',
        'Очерк',
        'Энциклопедия',
        'Словарь',
        'Справочник',
        'Терминологический словарь',
        'Биографический справочник',
        'Информационный бюллетень',
        'Информационный сборник',
        'Обзор',
        'Библиографический указатель',
        'Сборник нормативных документов',
        'Законодательный сборник',
        'Нормативно-правовое издание',
        'Стандарты',
        'Научно-практическое пособие',
        'Практическое руководство',
        'Сборник научно-практических материалов',
        'Инструкция',
        'Руководство',
        'Практическое пособие',
        'Роман',
        'Повесть',
        'Рассказ',
        'Поэма',
        'Пьеса',
        'Сборник стихотворений',
    ),
}


def upgrade():
    conn = op.get_bind()
    profiles = sa.table('document_types', sa.column('id', sa.Integer),
                        sa.column('name', sa.String), sa.column('config', sa.JSON))
    entries = sa.table('vocabulary_entries', sa.column('type_id', sa.Integer),
                       sa.column('tag', sa.String), sa.column('code', sa.String),
                       sa.column('value', sa.Text), sa.column('label', sa.Text),
                       sa.column('value_key', sa.String))
    book = conn.execute(sa.select(profiles.c.id, profiles.c.config)
                        .where(profiles.c.name == 'Книга').with_for_update()).one_or_none()
    if book is None:
        return
    for (tag, code), values in VALUES.items():
        field = next((row for row in book.config if row['tag'] == tag), None)
        if field is None:
            continue
        field.setdefault('vocabularies', {})[code] = {'auto_add': False, 'allow_edit': False}
        conn.execute(entries.delete().where(entries.c.type_id == book.id,
                                            entries.c.tag == tag, entries.c.code == code))
        conn.execute(entries.insert(), [
            {'type_id': book.id, 'tag': tag, 'code': code, 'value': value, 'label': '',
             'value_key': hashlib.sha256(unicodedata.normalize('NFC', value).encode()).hexdigest()}
            for value in values
        ])
    conn.execute(profiles.update().where(profiles.c.id == book.id).values(config=book.config))


def downgrade():
    # Preserve the installed classification and any subsequent changes.
    pass
