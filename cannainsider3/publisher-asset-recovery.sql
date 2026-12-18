CREATE TABLE IF NOT EXISTS publisher_asset_recovery (
    anchor TEXT PRIMARY KEY NOT NULL,
    authorization_sha TEXT NOT NULL,
    capsule_sha256 TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    archive_sha256 TEXT NOT NULL,
    bundle_sha256 TEXT NOT NULL,
    config_sha256 TEXT NOT NULL,
    run_id TEXT NOT NULL,
    run_attempt TEXT NOT NULL,
    FOREIGN KEY(anchor) REFERENCES publisher_asset_attempts(anchor)
);
