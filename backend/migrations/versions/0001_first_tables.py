"""first tables"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "login_failure",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("source", sa.LargeBinary(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_login_failure")),
    )
    op.create_index(op.f("ix_login_failure_source_at"), "login_failure", ["source", "at"], unique=False)
    op.create_table(
        "organization",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization")),
        sa.UniqueConstraint("name", name=op.f("uq_organization_name")),
    )
    op.create_table(
        "app_user",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organization.id"],
            name=op.f("fk_app_user_organization_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_user")),
        sa.UniqueConstraint("email", name=op.f("uq_app_user_email")),
    )
    op.create_index(op.f("ix_app_user_organization_id"), "app_user", ["organization_id"], unique=False)
    op.create_table(
        "site",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("location", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organization.id"], name=op.f("fk_site_organization_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site")),
        sa.UniqueConstraint("organization_id", "name", name=op.f("uq_site_organization_id_name")),
    )
    op.create_table(
        "column_unit",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("product", sa.Text(), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("grades", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("initial_grade", sa.Text(), nullable=False),
        sa.Column("lab_lag_minutes", sa.Integer(), nullable=False),
        sa.Column("steam_cost_per_t", sa.Double(), nullable=True),
        sa.Column("currency", sa.Text(), nullable=True),
        sa.Column("data_note", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("lab_lag_minutes >= 0", name=op.f("ck_column_unit_lag_not_negative")),
        sa.CheckConstraint("steam_cost_per_t >= 0", name=op.f("ck_column_unit_cost_not_negative")),
        sa.ForeignKeyConstraint(
            ["site_id"], ["site.id"], name=op.f("fk_column_unit_site_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_column_unit")),
        sa.UniqueConstraint("site_id", "name", name=op.f("uq_column_unit_site_id_name")),
    )
    op.create_table(
        "site_member",
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["site_id"], ["site.id"], name=op.f("fk_site_member_site_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["app_user.id"], name=op.f("fk_site_member_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("site_id", "user_id", name=op.f("pk_site_member")),
    )
    op.create_index(op.f("ix_site_member_user_id"), "site_member", ["user_id"], unique=False)
    op.create_table(
        "user_session",
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["app_user.id"], name=op.f("fk_user_session_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_user_session")),
    )
    op.create_index(op.f("ix_user_session_expires_at"), "user_session", ["expires_at"], unique=False)
    op.create_index(op.f("ix_user_session_user_id"), "user_session", ["user_id"], unique=False)
    op.create_table(
        "data_file",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("date_order", sa.Text(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("uploaded_by_id", sa.Uuid(), nullable=False),
        sa.Column("report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('historian', 'lab', 'events', 'tag_list')", name=op.f("ck_data_file_kind_known")
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'importing', 'imported', 'failed')", name=op.f("ck_data_file_status_known")
        ),
        sa.ForeignKeyConstraint(
            ["column_id"], ["column_unit.id"], name=op.f("fk_data_file_column_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_id"], ["app_user.id"], name=op.f("fk_data_file_uploaded_by_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_file")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_data_file_storage_key")),
    )
    op.create_index(op.f("ix_data_file_column_id"), "data_file", ["column_id"], unique=False)
    op.create_index(
        "uq_data_file_content",
        "data_file",
        ["column_id", "kind", "sha256"],
        unique=True,
        postgresql_where=sa.text("status <> 'failed'"),
    )
    op.create_table(
        "event",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("start_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grade", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.CheckConstraint("source IN ('file', 'manual')", name=op.f("ck_event_source_known")),
        sa.CheckConstraint(
            "type <> 'grade_change' OR grade IS NOT NULL", name=op.f("ck_event_grade_change_has_grade")
        ),
        sa.CheckConstraint(
            "type IN ('shutdown', 'grade_change', 'calibration', 'quality_override', 'maintenance')",
            name=op.f("ck_event_type_known"),
        ),
        sa.CheckConstraint("end_ts > start_ts", name=op.f("ck_event_end_after_start")),
        sa.ForeignKeyConstraint(
            ["column_id"], ["column_unit.id"], name=op.f("fk_event_column_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event")),
        sa.UniqueConstraint(
            "column_id", "type", "start_ts", "end_ts", name=op.f("uq_event_column_id_type_start_ts_end_ts")
        ),
    )
    op.create_table(
        "mapping",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["column_id"], ["column_unit.id"], name=op.f("fk_mapping_column_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["app_user.id"], name=op.f("fk_mapping_created_by_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mapping")),
        sa.UniqueConstraint("column_id", "version", name=op.f("uq_mapping_column_id_version")),
    )
    op.create_table(
        "rule_set",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["approved_by_id"], ["app_user.id"], name=op.f("fk_rule_set_approved_by_id")),
        sa.ForeignKeyConstraint(
            ["column_id"], ["column_unit.id"], name=op.f("fk_rule_set_column_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["app_user.id"], name=op.f("fk_rule_set_created_by_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rule_set")),
        sa.UniqueConstraint("column_id", "version", name=op.f("uq_rule_set_column_id_version")),
    )
    op.create_table(
        "tag",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("file_unit", sa.Text(), nullable=False),
        sa.Column("count", sa.BigInteger(), nullable=False),
        sa.Column("first", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last", sa.DateTime(timezone=True), nullable=True),
        sa.Column("minimum", sa.Double(), nullable=True),
        sa.Column("maximum", sa.Double(), nullable=True),
        sa.Column("spark", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("source IN ('historian', 'lab')", name=op.f("ck_tag_source_known")),
        sa.ForeignKeyConstraint(
            ["column_id"], ["column_unit.id"], name=op.f("fk_tag_column_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tag")),
        sa.UniqueConstraint("column_id", "source", "name", name=op.f("uq_tag_column_id_source_name")),
    )
    op.create_table(
        "tag_info",
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["column_id"], ["column_unit.id"], name=op.f("fk_tag_info_column_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("column_id", "name", name=op.f("pk_tag_info")),
    )
    op.create_table(
        "analysis_run",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
        sa.Column("engine_version", sa.Text(), nullable=False),
        sa.Column("mapping_id", sa.Uuid(), nullable=False),
        sa.Column("rule_set_id", sa.Uuid(), nullable=False),
        sa.Column("rules_approved", sa.Boolean(), nullable=False),
        sa.Column("files", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("events", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("accepted", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tag_health", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("balance", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint("kind IN ('full', 'quality')", name=op.f("ck_analysis_run_kind_known")),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')", name=op.f("ck_analysis_run_status_known")
        ),
        sa.ForeignKeyConstraint(
            ["column_id"], ["column_unit.id"], name=op.f("fk_analysis_run_column_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"], ["app_user.id"], name=op.f("fk_analysis_run_created_by_id")
        ),
        sa.ForeignKeyConstraint(["mapping_id"], ["mapping.id"], name=op.f("fk_analysis_run_mapping_id")),
        sa.ForeignKeyConstraint(["rule_set_id"], ["rule_set.id"], name=op.f("fk_analysis_run_rule_set_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_run")),
    )
    op.create_index(
        op.f("ix_analysis_run_column_id_created_at"),
        "analysis_run",
        ["column_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_analysis_run_active",
        "analysis_run",
        ["column_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_table(
        "lab_result",
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("data_file_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["data_file_id"], ["data_file.id"], name=op.f("fk_lab_result_data_file_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tag.id"], name=op.f("fk_lab_result_tag_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("tag_id", "ts", name=op.f("pk_lab_result")),
    )
    op.create_table(
        "reading",
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("data_file_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["tag_id"], ["tag.id"], name=op.f("fk_reading_tag_id"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("tag_id", "ts", name=op.f("pk_reading")),
    )
    op.create_table(
        "tag_mapping",
        sa.Column("mapping_id", sa.Uuid(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.Column("meaning", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["mapping_id"], ["mapping.id"], name=op.f("fk_tag_mapping_mapping_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tag.id"], name=op.f("fk_tag_mapping_tag_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("mapping_id", "tag_id", name=op.f("pk_tag_mapping")),
        sa.UniqueConstraint("mapping_id", "meaning", name=op.f("uq_tag_mapping_mapping_id_meaning")),
    )
    op.create_table(
        "deviation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("level_reason", sa.Text(), nullable=False),
        sa.Column("basis", sa.Text(), nullable=False),
        sa.Column("start_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grade", sa.Text(), nullable=False),
        sa.Column("comparables", postgresql.ARRAY(sa.BigInteger()), nullable=False),
        sa.Column("hours", sa.Double(), nullable=False),
        sa.Column("specific_steam", sa.Double(), nullable=False),
        sa.Column("expected", sa.Double(), nullable=False),
        sa.Column("expected_low", sa.Double(), nullable=False),
        sa.Column("expected_high", sa.Double(), nullable=False),
        sa.Column("excess_pct", sa.Double(), nullable=False),
        sa.Column("excess_steam_t", sa.Double(), nullable=False),
        sa.Column("excess_steam_low_t", sa.Double(), nullable=False),
        sa.Column("excess_steam_high_t", sa.Double(), nullable=False),
        sa.Column("estimated_value", sa.Double(), nullable=True),
        sa.Column("off_spec_share", sa.Double(), nullable=False),
        sa.Column("purity", sa.Double(), nullable=False),
        sa.Column("purity_limit", sa.Double(), nullable=False),
        sa.Column("purity_sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("conditions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("checks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("kind IN ('high_steam', 'off_spec_steam')", name=op.f("ck_deviation_kind_known")),
        sa.CheckConstraint("level IN ('investigate', 'watch')", name=op.f("ck_deviation_level_known")),
        sa.CheckConstraint("basis IN ('product', 'feed')", name=op.f("ck_deviation_basis_known")),
        sa.ForeignKeyConstraint(
            ["run_id"], ["analysis_run.id"], name=op.f("fk_deviation_run_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deviation")),
        sa.UniqueConstraint("run_id", "index", name=op.f("uq_deviation_run_id_index")),
    )
    op.create_table(
        "quality_issue",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("meaning", sa.Text(), nullable=True),
        sa.Column("tag", sa.Text(), nullable=True),
        sa.Column("start_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"], ["analysis_run.id"], name=op.f("fk_quality_issue_run_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quality_issue")),
    )
    op.create_index(
        op.f("ix_quality_issue_run_id_start_ts"), "quality_issue", ["run_id", "start_ts"], unique=False
    )
    op.create_table(
        "operating_period",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("start_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("grade", sa.Text(), nullable=True),
        sa.Column("basis", sa.Text(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("purity_sampled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("off_spec_share", sa.Double(), nullable=True),
        sa.Column("expected", sa.Double(), nullable=True),
        sa.Column("expected_low", sa.Double(), nullable=True),
        sa.Column("expected_high", sa.Double(), nullable=True),
        sa.Column("comparables", postgresql.ARRAY(sa.BigInteger()), nullable=False),
        sa.Column("deviation_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("basis IN ('product', 'feed')", name=op.f("ck_operating_period_basis_known")),
        sa.ForeignKeyConstraint(
            ["deviation_id"],
            ["deviation.id"],
            name=op.f("fk_operating_period_deviation_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["analysis_run.id"], name=op.f("fk_operating_period_run_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("run_id", "index", name=op.f("pk_operating_period")),
    )
    op.create_index(
        op.f("ix_operating_period_deviation_id"), "operating_period", ["deviation_id"], unique=False
    )
    op.create_table(
        "review",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("deviation_id", sa.Uuid(), nullable=False),
        sa.Column("conclusion", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("minutes_spent", sa.Integer(), nullable=True),
        sa.Column("reviewed_by_id", sa.Uuid(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("carried_over", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "conclusion IN ('useful', 'known', 'false', 'unclear')", name=op.f("ck_review_conclusion_known")
        ),
        sa.ForeignKeyConstraint(
            ["deviation_id"], ["deviation.id"], name=op.f("fk_review_deviation_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["app_user.id"], name=op.f("fk_review_reviewed_by_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review")),
    )
    op.create_index(op.f("ix_review_deviation_id"), "review", ["deviation_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_review_deviation_id"), table_name="review")
    op.drop_table("review")
    op.drop_index(op.f("ix_operating_period_deviation_id"), table_name="operating_period")
    op.drop_table("operating_period")
    op.drop_index(op.f("ix_quality_issue_run_id_start_ts"), table_name="quality_issue")
    op.drop_table("quality_issue")
    op.drop_table("deviation")
    op.drop_table("tag_mapping")
    op.drop_table("reading")
    op.drop_table("lab_result")
    op.drop_index(
        "uq_analysis_run_active",
        table_name="analysis_run",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.drop_index(op.f("ix_analysis_run_column_id_created_at"), table_name="analysis_run")
    op.drop_table("analysis_run")
    op.drop_table("tag_info")
    op.drop_table("tag")
    op.drop_table("rule_set")
    op.drop_table("mapping")
    op.drop_table("event")
    op.drop_index(
        "uq_data_file_content", table_name="data_file", postgresql_where=sa.text("status <> 'failed'")
    )
    op.drop_index(op.f("ix_data_file_column_id"), table_name="data_file")
    op.drop_table("data_file")
    op.drop_index(op.f("ix_user_session_user_id"), table_name="user_session")
    op.drop_index(op.f("ix_user_session_expires_at"), table_name="user_session")
    op.drop_table("user_session")
    op.drop_index(op.f("ix_site_member_user_id"), table_name="site_member")
    op.drop_table("site_member")
    op.drop_table("column_unit")
    op.drop_table("site")
    op.drop_index(op.f("ix_app_user_organization_id"), table_name="app_user")
    op.drop_table("app_user")
    op.drop_table("organization")
    op.drop_index(op.f("ix_login_failure_source_at"), table_name="login_failure")
    op.drop_table("login_failure")
