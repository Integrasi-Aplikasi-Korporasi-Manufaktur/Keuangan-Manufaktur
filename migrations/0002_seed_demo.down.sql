DELETE FROM journal_lines WHERE entry_id <= 10;
DELETE FROM journal_entries WHERE id <= 10;
DELETE FROM audit_events WHERE request_id LIKE 'seed-%';

