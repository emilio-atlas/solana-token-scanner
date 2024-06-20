-- Migration 005: Quick scan setting (per-group)
-- When enabled, initial scan is fast (~3-5s); full data loads on first detail click.

ALTER TABLE group_settings
ADD COLUMN IF NOT EXISTS quick_scan_enabled BOOLEAN DEFAULT false;

COMMENT ON COLUMN group_settings.quick_scan_enabled IS 'Use quick scan (fast first response); full data on first Holders/First Buyers click';
