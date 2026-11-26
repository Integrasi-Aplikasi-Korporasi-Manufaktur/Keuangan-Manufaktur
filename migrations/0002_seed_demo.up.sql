-- Data seed simulasi, terpisah dari perubahan skema.
INSERT INTO journal_entries (id, period, posted_on, memo) VALUES
    (1, '2026-01', '2026-01-01', 'saldo awal simulasi'),
    (2, '2026-11', '2026-11-19', 'invoice penjualan (seed)'),
    (3, '2026-11', '2026-11-19', 'DP dipotong (seed)'),
    (4, '2026-11', '2026-11-19', 'HPP (seed)'),
    (5, '2026-11', '2026-11-19', 'credit note (seed)'),
    (6, '2026-11', '2026-11-20', 'pembayaran invoice (seed)'),
    (7, '2026-11', '2026-11-25', 'utang vendor (seed)'),
    (8, '2026-11', '2026-11-26', 'pembayaran vendor (seed)'),
    (9, '2026-11', '2026-11-30', 'accrual gaji (seed)'),
    (10, '2026-12', '2026-12-01', 'pembayaran payroll (seed)');

INSERT INTO journal_lines (entry_id, account, debit_minor, credit_minor) VALUES
    (1, 'Kas', 200000000, 0),
    (1, 'Persediaan', 100000000, 0),
    (1, 'Ekuitas', 0, 300000000),
    (2, 'Piutang', 111000000, 0),
    (2, 'Pendapatan', 0, 100000000),
    (2, 'PPN Keluar', 0, 11000000),
    (3, 'CustomerAdvance', 27000000, 0),
    (3, 'Piutang', 0, 27000000),
    (4, 'HPP', 62000000, 0),
    (4, 'Persediaan', 0, 62000000),
    (5, 'Retur Penjualan', 2250000, 0),
    (5, 'Piutang', 0, 2250000),
    (6, 'Kas', 81750000, 0),
    (6, 'Piutang', 0, 81750000),
    (7, 'Persediaan', 19980000, 0),
    (7, 'Utang Usaha', 0, 19980000),
    (8, 'Utang Usaha', 19980000, 0),
    (8, 'Kas', 0, 19980000),
    (9, 'Beban Gaji', 80218841, 0),
    (9, 'Utang Gaji', 0, 80218841),
    (10, 'Utang Gaji', 80218841, 0),
    (10, 'Kas', 0, 80218841);

INSERT INTO audit_events (who, what, before_json, after_json, request_id) VALUES
    ('finance-staff', 'invoice', '{}', '{"invoice_no": "INV-2026-0042"}', 'seed-invoice-001'),
    ('finance-manager', 'payment-approve', '{"status": "PENDING"}', '{"status": "PAID"}', 'seed-payment-001'),
    ('finance-manager', 'period-close', '{}', '{"period": "2026-11", "closed_at": "2026-12-05"}', 'seed-close-001');
