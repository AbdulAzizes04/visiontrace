from sqlalchemy import text
from sqlalchemy.engine import Engine


COLUMN_MIGRATIONS = {
    "investigations": [
        ("incident_type", "VARCHAR(100)"),
        ("incident_location", "VARCHAR(256)"),
        ("incident_date", "VARCHAR(64)"),
        ("incident_summary", "TEXT"),
        ("consent_recorded", "BOOLEAN DEFAULT 1"),
        ("consent_purpose", "TEXT"),
        ("legal_basis", "VARCHAR(256) DEFAULT 'Authorized Investigative Review (Decision Support Only)'"),
        ("retention_days", "INTEGER DEFAULT 90"),
        ("retention_expires_at", "DATETIME"),
        ("anonymize_by_default", "BOOLEAN DEFAULT 0"),
    ],
    "videos": [
        ("anime_file_path", "VARCHAR(512)"),
    ],
    "person_tracks": [
        ("relative_height_ratio", "FLOAT"),
        ("dominant_upper_color", "VARCHAR(64)"),
        ("dominant_lower_color", "VARCHAR(64)"),
        ("cluster_id", "INTEGER"),
    ],
    "suspect_candidates": [
        ("height_score", "FLOAT DEFAULT 0.0"),
        ("confidence_label", "VARCHAR(256)"),
        ("reviewer_notes", "TEXT"),
        ("reviewed_by", "VARCHAR(64)"),
        ("reviewed_at", "DATETIME"),
    ],
}


def run_safe_migrations(engine: Engine) -> None:
    """
    Idempotently adds missing columns to existing SQLite tables
    without dropping or modifying any existing investigation data.
    """
    with engine.begin() as conn:
        for table_name, columns in COLUMN_MIGRATIONS.items():
            try:
                rows = conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
                existing_cols = {row[1] for row in rows}
            except Exception:
                continue

            if not existing_cols:
                continue

            for col_name, col_type in columns:
                if col_name not in existing_cols:
                    conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}")
                    )
