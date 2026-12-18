"""Local self-test with generated inputs and temporary issuer keys. No model call."""

import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from openpyxl import Workbook

from micromanager_pptx.audit_rules import Audit
from micromanager_pptx.governance import (
    Caller,
    Grant,
    SignedStatus,
    Status,
    Ticket,
    message,
    sign,
    workspace,
)
from micromanager_pptx.governed_delivery import Gate
from micromanager_pptx.governed_log import GENESIS, record, verify_log
from micromanager_pptx.lifecycle import digest


def main():
    # In deployment the signing key belongs to a separate approval service.
    issuer = Ed25519PrivateKey.generate()
    log_signer = Ed25519PrivateKey.generate()
    now = int(time.time())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        docs = root / "evidence"
        docs.mkdir()
        source = docs / "Quarter.xlsx"
        wb = Workbook()
        wb.active.title = "Results"
        wb.active.append(["Net income", 125])
        wb.save(source)
        p = Audit.model_validate(
            {
                "as_of": datetime.now(UTC).date().isoformat(),
                "domain": "Operations",
                "period": "Q1",
                "files": [{"file": source.name, "sha256": digest(source.read_bytes())}],
                "fields": {
                    "total": {
                        "file": source.name,
                        "sheet": "Results",
                        "cell": "B1",
                        "anchor": "Net income",
                    }
                },
                "rules": {
                    "net": {"label": "Net income", "unit": "USD", "add": ["total"]}
                },
                "claims": [
                    {
                        "id": "item",
                        "request": "Check the bottom line.",
                        "proposed": "125",
                        "unit": "USD",
                        "period": "Q1",
                    }
                ],
            }
        )
        caller = Caller(
            tenant="example",
            principal="reader",
            department="finance",
            client="demo",
            provider="local",
            region="local",
        )
        grant = Grant.model_validate(
            {
                "reference": "sample",
                "caller": caller,
                "workspace": workspace(docs),
                "start": now - 1,
                "end": now + 600,
                "plan": p.fingerprint,
                "read": True,
                "vocabulary": [
                    {"phrase": "bottom line", "measure": "net", "review": "sample_term"}
                ],
            }
        )
        ticket = Ticket(plan=p, grant=grant, signature=sign(grant, issuer))
        state_path = root / "status.json"

        def set_access(*, active):
            state = Status(
                grant=digest(message(grant)),
                start=now - 1,
                end=now + 300,
                active=active,
            )
            state_path.write_text(
                SignedStatus(
                    state=state, signature=sign(state, issuer)
                ).model_dump_json(),
                encoding="utf8",
            )

        set_access(active=True)
        gate = Gate(
            ticket,
            caller,
            docs,
            issuer.public_key().public_bytes_raw().hex(),
            state_path,
        )
        assert gate.question() is None
        raw = gate.report()
        result = gate.verify(raw)
        row = result["records"][0]
        assert row["status"] == "match" and row["via"] == "vocabulary"
        first = record(gate, raw, "{}", 0, GENESIS, now + 3600, log_signer)
        set_access(active=False)
        blocked = gate.report()
        assert gate.verify(blocked)["status"] == "denied"
        second = record(gate, blocked, "{}", 0, first.head, now + 3600, log_signer)
        verify_log(
            [first, second],
            log_signer.public_key().public_bytes_raw().hex(),
            second.head,
        )
        print("Local match, revocation and signed record verification passed.")


if __name__ == "__main__":
    main()
