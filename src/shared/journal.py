"""Jurnal dan laporan turunannya. Fungsi di sini murni, tanpa I/O."""

from __future__ import annotations

from datetime import date, datetime, timedelta

ASSETS = ("Kas", "Piutang", "Persediaan", "PPN Masukan")
LIABILITIES = (
    "Utang Usaha",
    "Utang Gaji",
    "Utang PPh 21",
    "Utang BPJS",
    "CustomerAdvance",
    "PPN Keluar",
)
EXPENSES = ("Retur Penjualan", "HPP", "Beban Gaji", "Beban Perbaikan")
REVENUE = ("Pendapatan",)
BUCKETS = ("0-30", "31-60", "61-90", ">90")

Line = dict[str, object]
Entry = dict[str, object]


def entry(period: str, posted_on: str, memo: str, lines: list[Line]) -> Entry:
    debit = sum(int(line.get("debit", 0)) for line in lines)
    credit = sum(int(line.get("credit", 0)) for line in lines)
    if debit != credit:
        raise ValueError("Jurnal tidak seimbang")
    return {"period": period, "date": posted_on, "memo": memo, "lines": lines}


def line(account: str, debit: int = 0, credit: int = 0) -> Line:
    return {"account": account, "debit": debit, "credit": credit}


def _selected(entries: list[Entry], period: str | None, to_date: str | None) -> list[Entry]:
    selected = []
    for item in entries:
        if period is not None and item["period"] != period:
            continue
        if to_date is not None and str(item["date"]) > to_date:
            continue
        selected.append(item)
    return selected


def net_balances(
    entries: list[Entry], *, period: str | None = None, to_date: str | None = None
) -> dict[str, int]:
    result = {account: 0 for account in ASSETS + LIABILITIES + EXPENSES + REVENUE + ("Ekuitas",)}
    for item in _selected(entries, period, to_date):
        for row in item["lines"]:
            account = str(row["account"])
            result[account] = result.get(account, 0) + int(row.get("debit", 0)) - int(row.get("credit", 0))
    return result


def profit_loss(entries: list[Entry], period: str) -> dict[str, object]:
    balances = net_balances(entries, period=period)
    revenue = -balances["Pendapatan"]
    retur = balances["Retur Penjualan"]
    hpp = balances["HPP"]
    salary = balances["Beban Gaji"]
    repair = balances["Beban Perbaikan"]
    return {
        "period": period,
        "revenue_minor": revenue,
        "retur_minor": retur,
        "hpp_minor": hpp,
        "salary_expense_minor": salary,
        "repair_expense_minor": repair,
        "profit_minor": revenue - retur - hpp - salary - repair,
    }


def balance_sheet(entries: list[Entry], to_date: str) -> dict[str, object]:
    balances = net_balances(entries, to_date=to_date)
    assets = {account: balances.get(account, 0) for account in ASSETS}
    liabilities = {account: -balances.get(account, 0) for account in LIABILITIES}
    profit = -sum(balances.get(account, 0) for account in REVENUE + EXPENSES)
    equity = -balances.get("Ekuitas", 0) + profit
    total_assets = sum(assets.values())
    total_liabilities_equity = sum(liabilities.values()) + equity
    return {
        "as_of": to_date,
        "assets": assets,
        "liabilities": liabilities,
        "equity_minor": equity,
        "total_assets_minor": total_assets,
        "total_liabilities_equity_minor": total_liabilities_equity,
        "balanced": total_assets == total_liabilities_equity,
    }


def aging(invoices: dict[str, dict[str, object]], as_of: str) -> dict[str, object]:
    today = date.fromisoformat(as_of)
    buckets = {bucket: 0 for bucket in BUCKETS}
    for invoice in invoices.values():
        if invoice.get("internal_status") == "PAID":
            continue
        due = date.fromisoformat(str(invoice["due_date"]))
        days = (today - due).days
        if days <= 30:
            bucket = "0-30"
        elif days <= 60:
            bucket = "31-60"
        elif days <= 90:
            bucket = "61-90"
        else:
            bucket = ">90"
        buckets[bucket] += int(invoice["receivable_minor"])
    return {"as_of": as_of, "buckets_minor": buckets}


def close_date(period: str) -> str:
    first = datetime.strptime(f"{period}-01", "%Y-%m-%d")
    following = first.replace(day=28) + timedelta(days=4)
    return f"{following.year:04d}-{following.month:02d}-05"
