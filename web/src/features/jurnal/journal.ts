import type { Entry, Line } from "../../types";

export type AccountKind = "Aset" | "Liabilitas" | "Ekuitas" | "Pendapatan" | "Pengurang pendapatan" | "Beban";

const KINDS: Record<string, AccountKind> = {
  Kas: "Aset",
  Piutang: "Aset",
  Persediaan: "Aset",
  "PPN Masukan": "Aset",
  "Utang Usaha": "Liabilitas",
  "Utang Gaji": "Liabilitas",
  "Utang PPh 21": "Liabilitas",
  "Utang BPJS": "Liabilitas",
  CustomerAdvance: "Liabilitas",
  "PPN Keluar": "Liabilitas",
  Ekuitas: "Ekuitas",
  Pendapatan: "Pendapatan",
  "Retur Penjualan": "Pengurang pendapatan",
  HPP: "Beban",
  "Beban Gaji": "Beban",
  "Beban Perbaikan": "Beban",
};

export type EntryLine = { account: string; kind: AccountKind | null; count: number; amount: number };

export type EntryView = {
  date: string;
  activity: string;
  reference: string;
  debit: EntryLine[];
  credit: EntryLine[];
  total: number;
  balanced: boolean;
  difference: number;
};

function describe(memo: string): { activity: string; reference: string } {
  const raw = memo.startsWith("DEMO ") ? memo.slice(5) : memo;
  let m: RegExpMatchArray | null;

  if ((m = raw.match(/^Payroll accrual (\S+)$/))) return { activity: "Akrual gaji", reference: m[1] };
  if ((m = raw.match(/^Payment \d+ untuk bill (\S+)$/))) return { activity: "Pembayaran utang vendor", reference: m[1] };
  if ((m = raw.match(/^Vendor bill (\S+)$/))) return { activity: "Faktur pembelian vendor", reference: m[1] };
  if ((m = raw.match(/^Payment \d+ untuk (INV-\S+)$/))) return { activity: "Penerimaan pembayaran piutang", reference: m[1] };
  if ((m = raw.match(/^Invoice (\S+) untuk (\S+)$/))) return { activity: "Penerbitan faktur penjualan", reference: `${m[1]} · ${m[2]}` };
  if ((m = raw.match(/^CustomerAdvance application (\S+)$/))) return { activity: "Pemakaian uang muka pelanggan", reference: m[1] };
  if ((m = raw.match(/^CustomerAdvance (\S+) dari (\S+)$/))) return { activity: "Uang muka pelanggan", reference: `${m[1]} · ${m[2]}` };
  if ((m = raw.match(/^Credit(?:Note| note) (\S+) untuk (\S+)$/))) return { activity: "Nota kredit penjualan", reference: `${m[1]} · ${m[2]}` };
  if ((m = raw.match(/^Credit(?:Note| note) (\S+)$/))) return { activity: "Nota kredit penjualan", reference: m[1] };
  if ((m = raw.match(/^Payment (INV-SO-\S+)$/))) return { activity: "Penerimaan pembayaran piutang", reference: m[1] };
  if ((m = raw.match(/^Payment (INV-SUP-\S+)$/))) return { activity: "Pembayaran utang vendor", reference: m[1] };

  return { activity: raw, reference: "" };
}

function side(lines: Line[], column: "debit" | "credit"): EntryLine[] {
  const grouped = new Map<string, EntryLine>();
  for (const line of lines) {
    const amount = line[column];
    if (!amount) continue;
    const current = grouped.get(line.account);
    if (current) {
      current.amount += amount;
      current.count += 1;
    } else {
      grouped.set(line.account, {
        account: line.account,
        kind: KINDS[line.account] ?? null,
        count: 1,
        amount,
      });
    }
  }
  return [...grouped.values()];
}

export function entryView(entry: Entry): EntryView {
  const debit = entry.lines.reduce((sum, line) => sum + line.debit, 0);
  const credit = entry.lines.reduce((sum, line) => sum + line.credit, 0);
  return {
    date: entry.date,
    ...describe(entry.memo),
    debit: side(entry.lines, "debit"),
    credit: side(entry.lines, "credit"),
    total: debit,
    balanced: debit === credit,
    difference: Math.abs(debit - credit),
  };
}
