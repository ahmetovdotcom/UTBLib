"""Add an optional repeatable parallel title row to catalogue profiles."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0027_parallel_title'
down_revision = '0026_bibliography_field'
branch_labels = None
depends_on = None


def upgrade():
    profiles = sa.table('document_types', sa.column('id', sa.Integer), sa.column('config', JSONB))
    connection = op.get_bind()
    rows = connection.execute(sa.select(profiles.c.id, profiles.c.config).with_for_update()).all()
    parallel = {'tag': '945', 'label': 'Параллельное заглавие', 'required': False,
                'local': True, 'subfields': ['a']}
    for profile_id, config in rows:
        if any(row.get('tag') == '945' for row in config):
            continue
        position = next((i + 1 for i, row in enumerate(config) if row.get('tag') == '245'), len(config))
        connection.execute(profiles.update().where(profiles.c.id == profile_id)
                           .values(config=[*config[:position], parallel, *config[position:]]))


def downgrade():
    # Keep configured fields and recorded titles.
    pass
