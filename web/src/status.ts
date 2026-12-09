// Label dan nada status untuk badge. Kode asli tetap ditampilkan sebagai title.
export type Tone = "success" | "warning" | "danger" | "neutral";

const STATUS: Record<string, { label: string; tone: Tone }> = {
  PAID: { label: "Lunas", tone: "success" },
  UNPAID: { label: "Belum dibayar", tone: "warning" },
  PARTIAL: { label: "Dibayar sebagian", tone: "warning" },
  PARTIALLY_PAID: { label: "Dibayar sebagian", tone: "warning" },
  ISSUED: { label: "Terbit", tone: "warning" },
  MATCHED: { label: "Cocok 3 arah", tone: "warning" },
  POSTED: { label: "Diposting", tone: "success" },
  PENDING: { label: "Menunggu", tone: "warning" },
  APPROVED: { label: "Disetujui", tone: "success" },
  REJECTED: { label: "Ditolak", tone: "danger" },
  FAILED: { label: "Gagal", tone: "danger" },
  OPEN: { label: "Terbuka", tone: "success" },
  CLOSED: { label: "Ditutup", tone: "neutral" },
};

export function statusOf(code: string): { label: string; tone: Tone } {
  return STATUS[code] ?? { label: code, tone: "neutral" };
}

const PAYMENT_TYPES: Record<string, string> = {
  INVOICE: "Penerimaan invoice",
  VENDOR_BILL: "Bayar tagihan vendor",
  PAYROLL: "Gaji bersih",
  PAYROLL_PPH21: "Setor PPh 21",
  PAYROLL_BPJS: "Setor BPJS",
};

export const paymentType = (code: string) => PAYMENT_TYPES[code] ?? code;
