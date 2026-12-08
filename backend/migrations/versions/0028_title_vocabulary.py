"""Install the approved continuation-of-title vocabulary for books."""
import hashlib

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, insert

revision = '0028_title_vocabulary'
down_revision = '0027_parallel_title'
branch_labels = None
depends_on = None

VALUES = (
    'Учебник',
    'Учебное пособие',
    'Практикум',
    'Стандарт',
    'Нормативные акты',
    'Монография',
    'Сборник научных трудов',
    'Материалы конференции',
    'Инструктивно-методическое издание',
    'Практическое пособие',
    'Практическое руководство',
    'Учебно-методическое пособие',
    'Учебное наглядное пособие',
    'Рабочая тетрадь',
    'Самоучитель',
    'Хрестоматия',
    'Задачник',
    'Энциклопедия',
    'Словарь',
    'Энциклопедический словарь',
    'Языковой словарь',
    'Орфографический словарь',
    'Разговорник',
    'Толковый словарь',
    'Терминологический словарь',
    'Путеводитель',
    'Справочник',
    'Биобиблиографический справочник/словарь',
    'Биографический справочник/словарь',
    'Альманах',
    'Антология',
    'Документально-художественное издание',
    'Научно-художественное издание',
    'Издание для досуга',
)

def upgrade():
    profiles = sa.table('document_types', sa.column('id', sa.Integer),
                        sa.column('name', sa.String), sa.column('config', JSONB))
    entries = sa.table('vocabulary_entries', sa.column('type_id', sa.Integer),
                       sa.column('tag', sa.String), sa.column('code', sa.String),
                       sa.column('value', sa.Text), sa.column('label', sa.Text),
                       sa.column('value_key', sa.String))
    conn = op.get_bind()
    book = conn.execute(sa.select(profiles.c.id, profiles.c.config)
                        .where(profiles.c.name == 'Книга').with_for_update()).one_or_none()
    if book is None:
        return
    title = next((row for row in book.config if row.get('tag') == '245'), None)
    if title is None:
        return
    settings = title.setdefault('vocabularies', {}).setdefault('b', {})
    if settings.get('auto_add') is not False or 'allow_edit' not in settings:
        settings['auto_add'] = False
        settings.setdefault('allow_edit', True)
        conn.execute(profiles.update().where(profiles.c.id == book.id).values(config=book.config))

    desired = [{'type_id': book.id, 'tag': '245', 'code': 'b', 'value': value, 'label': '',
                'value_key': hashlib.sha256(value.encode()).hexdigest()} for value in VALUES]
    conn.execute(entries.delete().where(
        entries.c.type_id == book.id, entries.c.tag == '245', entries.c.code == 'b',
        entries.c.value.not_in(VALUES)))
    conn.execute(insert(entries).values(desired).on_conflict_do_nothing(
        index_elements=['type_id', 'tag', 'code', 'value_key']))


def downgrade():
    # Retain staff vocabulary edits after the upgrade.
    pass
