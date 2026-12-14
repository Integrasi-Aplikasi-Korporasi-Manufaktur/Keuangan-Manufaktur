"""E2E live 4 sistem: alur order CRM -> SCM (PO/GR/produksi/kirim) -> invoice Keuangan
-> pembayaran -> komplain kualitas -> credit note -> vendor debit note, ditambah
manpower SCM -> HRM -> payroll (termasuk lembur SCM).

Jalankan dengan semua server hidup (lihat docs/e2e-4-sistem.md):

    uv run --with requests python scripts/e2e_live.py

Semua alamat dan kunci dibaca dari env; default di bawah adalah setup
satu device (localhost). Untuk 4 device, isi *_URL dengan alamat/IP/ngrok
masing-masing divisi dan kunci sesuai .env tiap repo.
"""

from __future__ import annotations

import os
import re
import sys
import time
from datetime import date

import requests

CRM = os.getenv("CRM_URL", "http://127.0.0.1:8001").rstrip("/")
SCM = os.getenv("SCM_URL", "http://127.0.0.1:9001").rstrip("/")
HRM = os.getenv("HRM_URL", "http://127.0.0.1:5000").rstrip("/")
FIN = os.getenv("FINANCE_URL", "http://127.0.0.1:8000").rstrip("/")

SCM_KEY = os.getenv("E2E_SCM_KEY", "e2e-crm-key")  # CRM -> SCM (Bearer)
CHECKER_KEY = os.getenv("CHECKER_API_KEY", "")  # API key checker Keuangan (internal:write, beda dari maker)
PERIOD = os.getenv("E2E_PERIOD") or date.today().strftime("%Y-%m")

passed = 0


def ok(name: str, condition: bool, extra: object = "") -> None:
    global passed
    if not condition:
        raise SystemExit(f"GAGAL: {name} {extra}")
    passed += 1
    print(f"[OK] {name}")


def token(client_id: str, secret: str = "demo") -> dict:
    r = requests.post(f"{FIN}/oauth/token", json={"client_id": client_id, "client_secret": secret, "grant_type": "client_credentials"}, timeout=15)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def approve_pending(approval_id=None):
    """Setujui antrean approval manual Keuangan (balasan 202).

    Tanpa approval_id: setujui semua PENDING saat ini. Mengembalikan
    daftar (approval_id, status_code, cuplikan respons) untuk pemeriksaan
    di pemanggil yang menargetkan satu permintaan.
    """
    fin = token("fin-demo")
    if approval_id is None:
        r = requests.get(f"{FIN}/v1/approvals", params={"status": "PENDING"}, headers=fin, timeout=15)
        if r.status_code != 200:
            return []
        approval_id = [it.get("approval_id") or it.get("id") for it in r.json().get("items", [])]
    elif not isinstance(approval_id, list):
        approval_id = [approval_id]
    done = []
    for aid in approval_id:
        if aid is None:
            continue
        r = requests.post(f"{FIN}/v1/approvals/{aid}/approve", headers=fin, timeout=30)
        done.append((aid, r.status_code, r.text[:200]))
    return done


def main() -> None:
    for name, url in (("Keuangan", FIN + "/healthz"), ("CRM", CRM + "/health"),
                      ("HRM", HRM + "/health"), ("SCM", SCM + "/health")):
        r = requests.get(url, timeout=10)
        ok(f"health {name}", r.status_code == 200, r.status_code)

    crm_scm = {"Authorization": f"Bearer {SCM_KEY}"}
    fin_crm = token("crm-kel7")
    fin_demo = token("fin-demo")
    fin_scm = token("scm-kel8")

    # 1. CRM: pelanggan -> quotation -> SO -> confirm -> DP -> produksi ke SCM
    r = requests.post(f"{CRM}/v1/customers", json={
        "name": "PT E2E Live", "customer_type": "B2B", "credit_limit": 500_000_000}, timeout=15)
    ok("CRM buat pelanggan", r.status_code == 201, r.text)
    cid = r.json()["id"]

    staff = requests.get(f"{CRM}/v1/sales-staff", timeout=15).json()
    sales_id = next(e["id"] for e in staff if e.get("is_active"))
    r = requests.post(f"{CRM}/v1/quotations", json={
        "customer_id": cid, "sales_id": sales_id,
        "items": [{"product_id": "AIR-001", "quantity": 10}]}, timeout=30)
    ok("CRM quotation (produk SCM + diskon Keuangan)", r.status_code == 201, r.text)
    qid = r.json()["id"]
    for st in ("SENT", "APPROVED"):
        requests.patch(f"{CRM}/v1/quotations/{qid}/status", json={"status": st}, timeout=15)
    r = requests.post(f"{CRM}/v1/sales-orders", json={"quotation_id": qid, "payment_term_days": 30}, timeout=15)
    ok("CRM buat SO DRAFT", r.status_code == 201, r.text)
    so = r.json()
    oid, ref = so["id"], so["order_number"]

    r = requests.post(f"{CRM}/v1/sales-orders/{oid}/confirm", timeout=30)
    ok("CRM confirm (cek kredit Keuangan)", r.status_code == 200 and r.json()["status"] == "CONFIRMED", r.text)
    r = requests.post(f"{CRM}/v1/sales-orders/{oid}/advance", json={}, timeout=30)
    body = r.json()
    if body.get("approval_id") is not None:
        # MANUAL_APPROVAL_KINDS aktif: DP masuk antrean 202, setujui dulu di Keuangan.
        res = approve_pending(body["approval_id"])
        ok("Keuangan setujui DP (approval manual)", bool(res) and res[0][1] == 200, res)
        r = requests.get(f"{CRM}/v1/sales-orders/{oid}", timeout=15)
        body = r.json()
    ok("CRM catat DP 30% ke Keuangan", r.status_code == 200 and bool(body.get("advance_reference")) and not body.get("dp_pending"), body)
    r = requests.get(f"{SCM}/v1/scm/production-requests/{ref}", headers=crm_scm, timeout=15)
    ok("SCM menerima production request dari CRM",
       r.status_code == 200 and r.json()["status"] in ("MATERIAL_READY", "MATERIAL_SHORTAGE"), r.text)

    # 2. SCM web: produksi selesai -> biaya ke Keuangan + status ke CRM, lalu kirim -> invoice
    web = requests.Session()
    r = web.post(f"{SCM}/login", data={"username": "admin", "password": "panata123"}, timeout=15)
    ok("SCM login web", r.status_code == 200, r.status_code)
    r = web.post(f"{SCM}/orders/{ref}/produced", timeout=30)
    ok("SCM produksi selesai (biaya ke Keuangan)", r.status_code in (200, 302), r.status_code)
    approve_pending()
    r = web.post(f"{SCM}/orders/{ref}/ship", timeout=30)
    ok("SCM kirim barang (callback SHIPPED ke CRM)", r.status_code in (200, 302), r.status_code)
    approve_pending()
    r = requests.get(f"{CRM}/v1/sales-orders/{oid}", timeout=15)
    body = r.json()
    ok("CRM SO SHIPPED berinvoice", body["status"] == "SHIPPED" and bool(body.get("invoice_id")), body)
    total_minor = int(body.get("outstanding_amount") or body["invoice_total"])  # sisa setelah DP terpotong
    invoice_no = body.get("invoice_number") or f"INV-{ref}"
    # 3. Komplain kualitas: CRM -> SCM -> keputusan -> credit note -> vendor debit note
    #    (sebelum invoice dilunasi, supaya sisa piutang masih ada untuk dipotong)
    r = requests.post(f"{CRM}/v1/complaints", json={
        "sales_order_id": oid, "category": "QUALITY", "lot_no": "LOT-E2E-1",
        "description": "Filter udara robek dari produksi"}, timeout=30)
    ok("CRM komplain kualitas diteruskan ke SCM", r.status_code == 201 and r.json()["forwarded_to_scm"], r.text)
    complaint = r.json()
    cid_number = complaint["complaint_number"]
    page = web.get(f"{SCM}/complaints/{cid_number}", timeout=15).text
    m = re.search(r"SUP-\d+", page)
    ok("SCM telusur lot menemukan supplier", m is not None, page[:200])
    r = web.post(f"{SCM}/complaints/{cid_number}/status", timeout=30, data={
        "status": "RESOLVED", "decision": "POTONGAN_HARGA", "supplier_id": m.group(0),
        "note": "Elemen filter cacat dari supplier"})
    ok("SCM resolve komplain + callback ke CRM", r.status_code in (200, 302), r.status_code)
    r = requests.patch(f"{CRM}/v1/complaints/{complaint['id']}/decision", timeout=30,
                       json={"decision": "POTONGAN_HARGA", "credit_amount": 10_000})
    ok("CRM credit note ke Keuangan", r.status_code == 200, r.text)
    approve_pending()
    r = web.post(f"{SCM}/complaints/{cid_number}/debit-note", timeout=30, data={})
    ok("SCM minta vendor debit note ke Keuangan", r.status_code in (200, 302), r.status_code)
    approve_pending()
    page = web.get(f"{SCM}/complaints/{cid_number}", timeout=15).text
    ok("Keuangan callback debit note tercatat di SCM", re.search(r"VDN-\d+", page) is not None, page[:200])

    # 4. Keuangan: pembayaran sisa piutang maker-checker -> callback CRM COMPLETED
    if not CHECKER_KEY:
        raise SystemExit("CHECKER_API_KEY kosong: buat API key checker (internal:write) "
                         "via scripts/manage_api_key.py di Keuangan, lalu export ke env.")
    body = requests.get(f"{CRM}/v1/sales-orders/{oid}", timeout=15).json()
    total_minor = int(body.get("outstanding_amount") or body["invoice_total"])
    r = requests.post(f"{FIN}/v1/payments", headers={**fin_demo, "Idempotency-Key": f"payment:INVOICE:{invoice_no}:1"},
                      json={"reference_type": "INVOICE", "reference_id": invoice_no,
                            "paid_on": date.today().isoformat(), "amount_minor": total_minor}, timeout=15)
    ok("Keuangan buat pembayaran (maker)", r.status_code == 201, r.text)
    payment_id = r.json().get("payment_id") or r.json().get("id")
    r = requests.post(f"{FIN}/v1/payments/{payment_id}/approve",
                      headers={"X-API-Key": CHECKER_KEY, "Idempotency-Key": f"payment-approve:{payment_id}"},
                      timeout=15)
    ok("Keuangan approve pembayaran (checker)", r.status_code == 200, r.text)
    for _ in range(10):
        body = requests.get(f"{CRM}/v1/sales-orders/{oid}", timeout=15).json()
        if body["status"] == "COMPLETED":
            break
        time.sleep(1)
    ok("CRM SO COMPLETED setelah invoice lunas", body["status"] == "COMPLETED", body)

    # 5. Manpower SCM -> HRM, lalu sinkron status
    r = requests.post(f"{HRM}/oauth/token", json={"client_id": "kel8_scm", "client_secret": "secret-kel8-scm", "grant_type": "client_credentials"}, timeout=15)
    hrm_token = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = web.post(f"{SCM}/workforce/manpower", timeout=30, data={
        "department_code": "PRD", "position_title": "Operator Filter E2E",
        "headcount": "1", "reason": "E2E live", "order_id": ""})
    ok("SCM kirim manpower request ke HRM", r.status_code in (200, 302), r.status_code)
    page = web.get(f"{SCM}/workforce", timeout=15).text
    m = re.search(r"/workforce/manpower/(\d+)/sync", page)
    ok("Manpower tercatat di HRM (kode MR tampil)", m is not None, page[:200])
    if m:
        r = web.post(f"{SCM}/workforce/manpower/{m.group(1)}/sync", timeout=30, data={})
        page = web.get(f"{SCM}/workforce", timeout=15).text
        ok("Sinkron status manpower dari HRM tampil", "BELUM_CEK" in page or "APPROVED" in page, page[:200])

    # 6. Lembur SCM -> payroll HRM -> accrual Keuangan
    r = requests.get(f"{HRM}/api/v1/external/employees", params={"role": "SCM_OPS", "status": "AKTIF"},
                     headers=hrm_token, timeout=15)
    employees = r.json().get("items") or r.json().get("data") or []
    ok("HRM daftar SCM_OPS untuk petugas SCM", len(employees) != 0, r.text[:300])
    employee_code = employees[0]["employee_code"]
    r = web.post(f"{SCM}/workforce/overtime", timeout=15, data={
        "employee_code": employee_code, "work_date": f"{PERIOD}-15", "hours": "4", "note": "E2E live"})
    ok("SCM catat lembur", r.status_code in (200, 302), r.status_code)
    # Endpoint internal HRM wajib sesi login operator (bukan token OAuth eksternal).
    hrm_web = requests.Session()
    r = hrm_web.post(f"{HRM}/login", timeout=15, data={
        "username": os.environ.get("HRM_UI_USERNAME", "admin"),
        "password": os.environ.get("HRM_UI_PASSWORD", "hrm12345")})
    ok("HRM login operator", r.status_code == 200, r.status_code)
    r = hrm_web.post(f"{HRM}/api/v1/payroll/generate", json={"period": PERIOD, "sync_external": True}, timeout=60)
    ok("HRM generate payroll (lembur SCM disinkron)", r.status_code == 200, r.text[:300])
    run_id = r.json()["payroll_run"]["batch_code"]
    r = hrm_web.post(f"{HRM}/api/v1/payroll/{PERIOD}/submit-finance", timeout=60)
    ok("HRM kirim PayrollAccrual ke Keuangan", r.status_code == 200, r.text[:300])
    approve_pending()
    r = requests.get(f"{FIN}/v1/payroll-accruals/{run_id}", headers=token("hrm-kel12"), timeout=15)
    ok("Keuangan payroll accrual POSTED", r.status_code == 200 and r.json()["status"] == "POSTED", r.text)

    r = requests.get(f"{FIN}/v1/reports/budget", params={"period": "2026-11"}, headers=fin_scm, timeout=15)  # periode seed budget demo
    ok("SCM baca reports/budget (CC-200 ada)", r.status_code == 200 and "CC-200" in r.json()["budgets"], r.text)

    print(f"\nE2E LIVE SELESAI: {passed} pemeriksaan lolos")


if __name__ == "__main__":
    main()
