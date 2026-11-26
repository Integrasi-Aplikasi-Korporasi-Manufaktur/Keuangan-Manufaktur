DROP INDEX IF EXISTS idx_audit_events_created_at;
DROP INDEX IF EXISTS idx_audit_events_request_id;
DROP TABLE IF EXISTS audit_events;
DROP INDEX IF EXISTS idx_journal_entries_period;
DROP INDEX IF EXISTS idx_journal_lines_entry;
DROP TABLE IF EXISTS journal_lines;
DROP TABLE IF EXISTS journal_entries;
