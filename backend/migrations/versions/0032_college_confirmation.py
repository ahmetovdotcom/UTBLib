from alembic import op
import sqlalchemy as sa

revision = '0032_college_confirmation'
down_revision = '0031_edit_book_subtitles'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('copies', sa.Column('college_confirmed_at', sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column('copies', 'college_confirmed_at')
