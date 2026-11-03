"""agent runs BE-035

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-02
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('agent_run',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('subject_id', sa.UUID(), nullable=True),
    sa.Column('provider', sa.String(length=40), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tools_used', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('dismissed', sa.Boolean(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.CheckConstraint("kind IN ('investigation', 'triage', 'onboarding')", name=op.f('ck_agent_run_kind_valid')),
    sa.ForeignKeyConstraint(['org_id'], ['organization.id'], name=op.f('fk_agent_run_org_id_organization'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['app_user.id'], name=op.f('fk_agent_run_user_id_app_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_agent_run'))
    )
    op.create_index(op.f('ix_agent_run_org_id'), 'agent_run', ['org_id'], unique=False)
    op.create_index(op.f('ix_agent_run_subject_id'), 'agent_run', ['subject_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_agent_run_subject_id'), table_name='agent_run')
    op.drop_index(op.f('ix_agent_run_org_id'), table_name='agent_run')
    op.drop_table('agent_run')
