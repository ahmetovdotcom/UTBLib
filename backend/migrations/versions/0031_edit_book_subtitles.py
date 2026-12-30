"""Use lowercase initial letters in the book subtitle vocabulary."""
from alembic import op
import sqlalchemy as sa

from app.db import DocumentType, VocabularyEntry
from app.vocabulary import value_key

revision = '0031_edit_book_subtitles'
down_revision = '0030_book_classification'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    types = DocumentType.__table__
    entries = VocabularyEntry.__table__
    book = conn.execute(sa.select(types.c.id, types.c.config)
                        .where(types.c.name == 'Книга').with_for_update()).one_or_none()
    if book is None:
        return
    for field in book.config:
        if field['tag'] == '245':
            field.setdefault('vocabularies', {})['b'] = {'auto_add': False, 'allow_edit': True}
    conn.execute(types.update().where(types.c.id == book.id).values(config=book.config))
    rows = conn.execute(sa.select(entries.c.id, entries.c.value, entries.c.value_key)
                        .where(entries.c.type_id == book.id, entries.c.tag == '245',
                               entries.c.code == 'b').order_by(entries.c.id)).all()
    keys = {row.value_key for row in rows}
    for row in rows:
        value = row.value[:1].lower() + row.value[1:]
        key = value_key(value)
        if key == row.value_key:
            continue
        if key in keys:
            conn.execute(entries.delete().where(entries.c.id == row.id))
        else:
            conn.execute(entries.update().where(entries.c.id == row.id).values(value=value, value_key=key))
            keys.add(key)


def downgrade():
    pass
