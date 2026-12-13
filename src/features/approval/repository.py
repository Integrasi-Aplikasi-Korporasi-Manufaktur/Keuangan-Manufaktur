"""Penyimpanan antrean persetujuan, keputusan, audit, dan callback ke pemohon."""

from __future__ import annotations

import json

from sqlalchemy import text

from features.approval.service import KINDS
from features.order_to_cash import callbacks
from shared import events, idempotency
from shared.db import engine
from shared.errors import ApiError

COLUMNS = (
    "id, kind, requester, reference, amount_minor, status, reason, decided_by, decided_at,"
    " result_status, result_json, args_json, request_id, created_at"
)


def _body(row, *, with_request: bool = True) -> dict[str, object]:
    body: dict[str, object] = {
        "approval_id": int(row.id),
        "kind": row.kind,
        "kind_label": KINDS[row.kind].label if row.kind in KINDS else row.kind,
        "target": KINDS[row.kind].target if row.kind in KINDS else None,
        "status": row.status,
        "requester": row.requester,
        "reference": row.reference,
        "amount_minor": None if row.amount_minor is None else int(row.amount_minor),
        "currency": "IDR",
        "submitted_at": row.created_at.isoformat(),
        "decided_by": row.decided_by,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        "reason": row.reason,
        "result": json.loads(row.result_json) if row.result_json else None,
        "status_url": f"/v1/approvals/{int(row.id)}",
    }
    if with_request:
        body["request"] = json.loads(row.args_json)["payload"]
    return body


def _audit(connection, who: str, what: str, before: dict, after: dict, request_id: str) -> None:
    connection.execute(
        text(
            "INSERT INTO audit_events (who, what, before_json, after_json, request_id)"
            " VALUES (:who, :what, :before_json, :after_json, :request_id)"
        ),
        {
            "who": who,
            "what": what,
            "before_json": json.dumps(before, sort_keys=True),
            "after_json": json.dumps(after, sort_keys=True),
            "request_id": request_id,
        },
    )


def submit(kind: str, *, args: dict, reference: str, amount_minor: int | None) -> tuple[int, dict]:
    """Simpan permintaan sebagai PENDING. Kirim ulang dengan key sama mengembalikan status terakhir.

    Sesudah REJECTED, kirim ulang membuat attempt baru (202) dengan key efektif
    ``<key>#<id attempt terakhir>``; payload boleh berbeda. Selama attempt terakhir
    belum REJECTED, key lama tetap idempoten (409 bila payload berbeda).
    """

    created = False

    def _insert(connection, effective_key: str):
        nonlocal created
        created = True
        row = connection.execute(
            text(
                "INSERT INTO approval_requests (kind, requester, reference, amount_minor,"
                " idempotency_key, payload_hash, args_json, request_id)"
                " VALUES (:kind, :requester, :reference, :amount_minor, :key, :payload_hash,"
                " :args_json, :request_id)"
                f" RETURNING {COLUMNS}, payload_hash"
            ),
            {
                "kind": kind,
                "requester": args["actor"],
                "reference": reference,
                "amount_minor": amount_minor,
                "key": effective_key,
                "payload_hash": args["payload_hash"],
                "args_json": json.dumps(args, sort_keys=True),
                "request_id": args["request_id"],
            },
        ).first()
        _audit(
            connection,
            args["actor"],
            f"approval.submit {kind} {reference}",
            {},
            {"approval_id": int(row.id), "status": "PENDING"},
            args["request_id"],
        )
        return row

    with engine.begin() as connection:
        # Attempt terakhir untuk base key: key itu sendiri atau rantai ``key#<id>``.
        row = connection.execute(
            text(
                f"SELECT {COLUMNS}, payload_hash FROM approval_requests"
                " WHERE idempotency_key = :key OR starts_with(idempotency_key, :prefix)"
                " ORDER BY id DESC LIMIT 1"
            ),
            {"key": args["key"], "prefix": f"{args['key']}#"},
        ).first()
        if row is not None and row.status == "REJECTED":
            row = _insert(connection, f"{args['key']}#{int(row.id)}")
        else:
            # Permintaan yang sudah diposting sebelum gerbang aktif tetap dijawab idempoten.
            stored = idempotency.read(connection, args["key"], args["payload_hash"])
            if stored is not None:
                return stored
            if row is None:
                row = _insert(connection, args["key"])
            elif row.payload_hash != args["payload_hash"]:
                raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key yang sama dipakai dengan payload berbeda")
    if created:
        events.publish("approval.created", {"approval_id": int(row.id), "status": row.status})
    if row.status == "APPROVED":
        return int(row.result_status), json.loads(row.result_json)
    return 202, _body(row, with_request=False)


def _lock(connection, approval_id: int):
    row = connection.execute(
        text(f"SELECT {COLUMNS} FROM approval_requests WHERE id = :id FOR UPDATE"),
        {"id": approval_id},
    ).first()
    if row is None:
        raise ApiError(404, "APPROVAL_NOT_FOUND", f"Permintaan persetujuan {approval_id} tidak ada")
    if row.status != "PENDING":
        raise ApiError(409, "APPROVAL_NOT_PENDING", f"Permintaan {approval_id} sudah {row.status}")
    return row


def _enqueue_decision(connection, row, request_id: str) -> int | None:
    kind = KINDS.get(row.kind)
    if kind is None:
        return None
    base = {
        "CRM": callbacks.crm_base_url,
        "SCM": callbacks.scm_base_url,
        "HRM": callbacks.hrm_base_url,
    }[kind.target]()
    return callbacks.enqueue(
        connection,
        target=kind.target,
        url=f"{base}/api/v1/external/approvals/{int(row.id)}",
        payload={
            "approval_id": int(row.id),
            "kind": row.kind,
            "reference": row.reference,
            "status": row.status,
            "reason": row.reason,
            "decided_by": row.decided_by,
            "decided_at": row.decided_at.isoformat() if row.decided_at else None,
            "result": json.loads(row.result_json) if row.result_json else None,
        },
        key=f"approval:{int(row.id)}:{row.status}",
        request_id=request_id,
    )


def approve(approval_id: int, *, approver: str, request_id: str) -> dict[str, object]:
    from features.approval.executors import EXECUTORS

    with engine.begin() as connection:
        row = _lock(connection, approval_id)
        args = json.loads(row.args_json)
        # Posting memakai transaksi milik fitur asalnya; galat bisnis membatalkan persetujuan.
        status, result = EXECUTORS[row.kind](args)
        row = connection.execute(
            text(
                "UPDATE approval_requests SET status = 'APPROVED', decided_by = :approver,"
                " decided_at = now(), result_status = :status, result_json = :result"
                f" WHERE id = :id RETURNING {COLUMNS}"
            ),
            {"approver": approver, "status": status, "result": json.dumps(result, sort_keys=True), "id": approval_id},
        ).first()
        _audit(
            connection,
            approver,
            f"approval.approve {row.kind} {row.reference}",
            {"status": "PENDING"},
            {"status": "APPROVED", "approval_id": approval_id},
            request_id,
        )
        attempt_id = _enqueue_decision(connection, row, request_id)
    if attempt_id is not None:
        callbacks.attempt(attempt_id)
    events.publish("approval.decided", {"approval_id": approval_id, "status": "APPROVED"})
    return _body(row)


def reject(approval_id: int, *, approver: str, reason: str, request_id: str) -> dict[str, object]:
    with engine.begin() as connection:
        _lock(connection, approval_id)
        row = connection.execute(
            text(
                "UPDATE approval_requests SET status = 'REJECTED', decided_by = :approver,"
                f" decided_at = now(), reason = :reason WHERE id = :id RETURNING {COLUMNS}"
            ),
            {"approver": approver, "reason": reason, "id": approval_id},
        ).first()
        _audit(
            connection,
            approver,
            f"approval.reject {row.kind} {row.reference}",
            {"status": "PENDING"},
            {"status": "REJECTED", "approval_id": approval_id, "reason": reason},
            request_id,
        )
        attempt_id = _enqueue_decision(connection, row, request_id)
    if attempt_id is not None:
        callbacks.attempt(attempt_id)
    events.publish("approval.decided", {"approval_id": approval_id, "status": "REJECTED"})
    return _body(row)


def get(approval_id: int) -> dict[str, object]:
    with engine.connect() as connection:
        row = connection.execute(
            text(f"SELECT {COLUMNS} FROM approval_requests WHERE id = :id"), {"id": approval_id}
        ).first()
    if row is None:
        raise ApiError(404, "APPROVAL_NOT_FOUND", f"Permintaan persetujuan {approval_id} tidak ada")
    return _body(row)


def list_requests(status: str | None, limit: int) -> dict[str, object]:
    params: dict[str, object] = {"limit": limit}
    where = ""
    if status is not None:
        where = " WHERE status = :status"
        params["status"] = status
    with engine.connect() as connection:
        rows = connection.execute(
            text(f"SELECT {COLUMNS} FROM approval_requests{where} ORDER BY id DESC LIMIT :limit"),
            params,
        ).all()
        counts = connection.execute(
            text("SELECT status, COUNT(*) AS n FROM approval_requests GROUP BY status")
        ).all()
    totals = {"PENDING": 0, "APPROVED": 0, "REJECTED": 0}
    totals.update({row.status: int(row.n) for row in counts})
    return {"items": [_body(row) for row in rows], "counts": totals}
