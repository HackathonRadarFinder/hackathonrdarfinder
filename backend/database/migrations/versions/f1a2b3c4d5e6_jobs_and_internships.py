"""Employers, jobs and job skills for the /jobs and /internships API (JOB-01..JOB-03)."""
from alembic import op
import sqlalchemy as sa

revision = 'f1a2b3c4d5e6'
down_revision = 'e0f1a2b3c4d5'
branch_labels = depends_on = None


def upgrade():
    op.create_table('employers',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('normalized_name', sa.String(255), nullable=False, unique=True),
        sa.Column('website', sa.String(500)),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()))
    op.create_index('ix_employers_id', 'employers', ['id'])
    op.create_table('jobs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('employer_id', sa.Integer(), sa.ForeignKey('employers.id'), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('job_type', sa.String(20), nullable=False),
        sa.Column('seniority', sa.String(20)),
        sa.Column('location', sa.String(255)),
        sa.Column('country', sa.String(100)),
        sa.Column('remote_mode', sa.String(20)),
        sa.Column('compensation', sa.String(255)),
        sa.Column('eligibility', sa.Text()),
        sa.Column('description', sa.Text()),
        sa.Column('experience_min_years', sa.Integer()),
        sa.Column('experience_max_years', sa.Integer()),
        sa.Column('fresher_exception', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('fresher_eligible', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('application_url', sa.String(500), nullable=False),
        sa.Column('canonical_url', sa.String(500), unique=True),
        sa.Column('requisition_id', sa.String(120)),
        sa.Column('source', sa.String(100), nullable=False),
        sa.Column('source_url', sa.String(500)),
        sa.Column('posted_at', sa.DateTime()),
        sa.Column('first_published_at', sa.DateTime(), nullable=False),
        sa.Column('closing_date', sa.DateTime()),
        sa.Column('visible_until', sa.DateTime(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('closed_at', sa.DateTime()),
        sa.Column('last_checked_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('employer_id', 'requisition_id', name='uq_jobs_employer_requisition'))
    op.create_index('ix_jobs_id', 'jobs', ['id'])
    op.create_index('ix_jobs_employer_id', 'jobs', ['employer_id'])
    op.create_index('ix_jobs_title', 'jobs', ['title'])
    op.create_index('ix_jobs_country', 'jobs', ['country'])
    op.create_index('ix_jobs_remote_mode', 'jobs', ['remote_mode'])
    op.create_index('ix_jobs_fresher_eligible', 'jobs', ['fresher_eligible'])
    op.create_index('ix_jobs_listing', 'jobs', ['status', 'job_type', 'visible_until'])
    op.create_table('job_skills',
        sa.Column('job_id', sa.Integer(), sa.ForeignKey('jobs.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('skill', sa.String(50), primary_key=True))
    op.create_index('ix_job_skills_skill', 'job_skills', ['skill'])


def downgrade():
    op.drop_index('ix_job_skills_skill', table_name='job_skills')
    op.drop_table('job_skills')
    for name in ('ix_jobs_listing', 'ix_jobs_fresher_eligible', 'ix_jobs_remote_mode', 'ix_jobs_country',
                 'ix_jobs_title', 'ix_jobs_employer_id', 'ix_jobs_id'):
        op.drop_index(name, table_name='jobs')
    op.drop_table('jobs')
    op.drop_index('ix_employers_id', table_name='employers')
    op.drop_table('employers')
