"""Offline integrity smoke test with a temporary issuer, evidence and draft."""

import os
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from micromanager_pptx.audit_rules import Audit
from micromanager_pptx.governance import (
    Caller,
    Grant,
    SignedStatus,
    Status,
    Ticket,
    canonical,
    message,
    sign,
    workspace,
)
from micromanager_pptx.integrity import IntegrityGate
from micromanager_pptx.lifecycle import digest
from micromanager_pptx.reconcile import Permit, Recipe

FIXTURES = """
import {Workbook, SpreadsheetFile} from "@oai/artifact-tool";
for (const name of ["Evidence","Review"]) {
  const book = Workbook.create();
  const sheet = book.worksheets.add(name);
  sheet.getRange("B2:B8").format.columnWidth = 26;
  sheet.getRange("C2:C8").format.columnWidth = 15;
  sheet.getRange("B2").values = [["Operations (Q2)"]];
  sheet.getRange("B5:C7").values = [["Measure","USD"],["Parts",40],["Service",60]];
  if (name === "Evidence") {
    sheet.getRange("A6:A7").values = [["Parts"],["Service"]];
    sheet.getRange("B6:B7").values = [[null],[null]];
  } else {
    sheet.getRange("B8").values = [["Total"]];
    sheet.getRange("C8").formulas = [["=C7-C6"]];
  }
  book.recalculate();
  await (await SpreadsheetFile.exportXlsx(book)).save("docs/"+name+".xlsx");
}
"""


def main():
    node = Path(os.environ["MICROMANAGER_NODE"]).resolve(strict=True)
    runtime = Path(os.environ["MICROMANAGER_RUNTIME"]).resolve(strict=True)
    with tempfile.TemporaryDirectory(dir=runtime) as tmp:
        root = Path(tmp).resolve()
        docs, output = root / "docs", root / "copies"
        docs.mkdir()
        output.mkdir()
        subprocess.run(
            [str(node), "--input-type=module", "-e", FIXTURES],
            cwd=root,
            check=True,
            timeout=35,
        )
        original = {f.name: digest(f.read_bytes()) for f in docs.iterdir()}
        fields = {"C6": ("parts", "Parts"), "C7": ("service", "Service")}
        plan = Audit.model_validate(
            {
                "as_of": datetime.now(UTC).date().isoformat(),
                "domain": "Operations",
                "period": "Q2",
                "route": "adaptive",
                "files": [
                    {"file": "Evidence.xlsx", "sha256": original["Evidence.xlsx"]}
                ],
                "fields": {
                    name: {
                        "file": "Evidence.xlsx",
                        "sheet": "Evidence",
                        "cell": cell,
                        "anchor": label,
                    }
                    for cell, (name, label) in fields.items()
                },
                "rules": {
                    "total": {
                        "label": "Total",
                        "unit": "USD",
                        "add": ["parts", "service"],
                    }
                },
                "claims": [
                    {
                        "id": "first",
                        "request": "Check Review!C8.",
                        "proposed": "100",
                        "unit": "USD",
                        "period": "Q2",
                    }
                ],
            }
        )
        caller = Caller(
            tenant="sample",
            principal="analyst",
            department="finance",
            client="demo",
            provider="local",
            region="local",
        )
        # Production hosts receive these signatures from a separate authority.
        issuer = Ed25519PrivateKey.generate()
        now = int(time.time())
        grant = Grant(
            reference="sample",
            caller=caller,
            workspace=workspace(docs),
            start=now - 1,
            end=now + 300,
            plan=plan.fingerprint,
            read=True,
        )
        ticket = Ticket(plan=plan, grant=grant, signature=sign(grant, issuer))
        state = Status(
            grant=digest(message(grant)), start=grant.start, end=grant.end, active=True
        )
        path = root / "status.json"
        path.write_text(
            SignedStatus(state=state, signature=sign(state, issuer)).model_dump_json(),
            encoding="utf8",
        )
        recipe = Recipe.model_validate(
            {
                "authorization": digest(ticket.signature.encode()),
                "output_root": workspace(output),
                "job": "sample",
                "book": "Review.xlsx",
                "sha256": original["Review.xlsx"],
                "sheet": "Review",
                "period_cell": "B2",
                "period_text": "Operations (Q2)",
                "unit_cell": "C5",
                "unit": "USD",
                "inputs": {
                    cell: {"field": name, "label": label}
                    for cell, (name, label) in fields.items()
                },
                "targets": {
                    "C8": {
                        "measure": "total",
                        "label": "Total",
                        "formula": "=SUM(C6:C7)",
                    }
                },
                "create_copy": True,
                "withdraw": True,
            }
        )
        permit = Permit(recipe=recipe, signature=sign(recipe, issuer))
        gate = IntegrityGate(
            ticket,
            caller,
            docs,
            issuer.public_key().public_bytes_raw().hex(),
            path,
            permit,
            output,
        )
        assert gate.question() is None

        def call(action, preview="", expected=""):
            args = action, "{}", preview, expected
            return gate.accept(canonical(gate.perform(*args)).decode(), *args)

        first = call("preview")
        assert first["assessment"]["status"] == "repair"
        assert first["audit"]["records"][0]["status"] == "match"
        token = first["preview"]
        published = call("commit", token)
        assert published["status"] == "published", published["status"]
        assert call("commit", token) == published
        assert call("rollback", token, "0" * 64)["status"] == "blocked"
        assert call("rollback", token, published["copy"])["status"] == "withdrawn"
        assert not (output / "sample-active").exists()
        copy = output / "sample-withdrawn" / "copy.xlsx"
        assert digest(copy.read_bytes()) == published["copy"]
        assert {f.name: digest(f.read_bytes()) for f in docs.iterdir()} == original
        print(
            "Verified C8 from 20 to 100, two probes, repeat commit, wrong hash blocked, copy withdrawn, originals preserved."
        )


if __name__ == "__main__":
    main()
