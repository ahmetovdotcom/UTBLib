"""Add an optional MARC 504$a row to existing catalogue profiles."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0026_bibliography_field'
down_revision = '0025_report_templates'
branch_labels = None
depends_on = None


def upgrade():
    profiles = sa.table('document_types', sa.column('id', sa.Integer), sa.column('config', JSONB))
    connection = op.get_bind()
    rows = connection.execute(sa.select(profiles.c.id, profiles.c.config).with_for_update()).all()
    for profile_id, config in rows:
        if any(row.get('tag') == '504' for row in config):
            continue
        position = next((i for i, row in enumerate(config) if row.get('tag') == '520'), len(config))
        bibliography = {'tag': '504', 'label': 'Библиография', 'required': False,
                        'local': True, 'subfields': ['a']}
        connection.execute(profiles.update().where(profiles.c.id == profile_id)
                           .values(config=[*config[:position], bibliography, *config[position:]]))


def downgrade():
    # Retain profile edits made after upgrade, including custom settings for 504.
    pass
