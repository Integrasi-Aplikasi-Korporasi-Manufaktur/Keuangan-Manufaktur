const money = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 0 });

export const format = (value: number) => money.format(value);

export const moneyCell = (value: number) => `Rp ${format(value)}`;

// Pembayaran di atas Rp100.000.000 butuh dua checker (sama dengan backend).
export const SECOND_APPROVER_THRESHOLD = 100_000_000;
