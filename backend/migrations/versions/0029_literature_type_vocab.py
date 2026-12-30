"""Replace the book literature-type vocabulary."""
import hashlib

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, insert

revision = '0029_literature_type_vocab'
down_revision = '0028_title_vocabulary'
branch_labels = None
depends_on = None

VALUES = (
    'Официальное издание',
    'Научное издание',
    'Производственно-практическое издание',
    'Учебное издание',
    'Справочное издание',
    'Литературно-художественное издание',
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
    field = next((row for row in book.config if row.get('tag') == '952'), None)
    if field is None:
        return
    settings = field.setdefault('vocabularies', {}).setdefault('c', {})
    settings['auto_add'] = False
    settings.setdefault('allow_edit', True)
    conn.execute(profiles.update().where(profiles.c.id == book.id).values(config=book.config))

    conn.execute(entries.delete().where(
        entries.c.type_id == book.id, entries.c.tag == '952', entries.c.code == 'c',
        entries.c.value.not_in(VALUES)))
    desired = [{'type_id': book.id, 'tag': '952', 'code': 'c', 'value': value, 'label': '',
                'value_key': hashlib.sha256(value.encode()).hexdigest()} for value in VALUES]
    conn.execute(insert(entries).values(desired).on_conflict_do_nothing(
        index_elements=['type_id', 'tag', 'code', 'value_key']))


def downgrade():
    # Keep the current vocabulary and any subsequent staff edits.
    pass
