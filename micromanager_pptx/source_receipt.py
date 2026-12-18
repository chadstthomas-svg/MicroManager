"""Render verified worker results directly in a client, without model interpretation."""

from collections import defaultdict


def source_receipt(report):
    """Generate a plain text receipt, including every hold. Never infer a write from status."""
    saved = report.get("writes") == 1
    if saved and (
        not report.get("filename")
        or not report.get("sha256")
        or report.get("status") not in ("verified", "partial")
    ):
        raise ValueError("A saved copy needs a verified output record")
    title = f"Saved {report['filename']}" if saved else "No new file written"
    lines = [f"{title} · {report['status']}"]
    if report.get("reason"):
        lines.append(str(report["reason"]))
    if saved:
        lines.append("SHA-256 " + report["sha256"])
    if "locked_slides" in report:
        lines.append(
            "Protected slides · "
            + (", ".join(map(str, report["locked_slides"])) or "none")
        )
    if "hidden_slides" in report:
        lines.append(
            "Hidden slides · "
            + (", ".join(map(str, report["hidden_slides"])) or "none")
        )
    if saved and report.get("fixed"):
        lines.extend(["", "Verified repairs"])
        for slide, changes in report["fixed"].items():
            layers = defaultdict(list)
            for item in changes:
                layer, _, address = item.partition(".")
                layers[layer].append(address)
            lines.append(
                f"Slide {slide} · "
                + " · ".join(
                    f"{layer} {', '.join(cells)}" for layer, cells in layers.items()
                )
            )
    if report.get("review_cells"):
        lines.extend(["", "Unchanged cells requiring review"])
        for slide, cells in report["review_cells"].items():
            lines.append(
                f"Slide {slide} · "
                + ", ".join(
                    f"{addr} ({reason.replace('_', ' ')})"
                    for addr, reason in cells.items()
                )
            )
    if report.get("verified_claims") or report.get("review_claims"):
        lines.extend(["", "Narrative checks · wording preserved"])
        if report.get("verified_claims"):
            lines.append(
                "Verified on slides " + ", ".join(map(str, report["verified_claims"]))
            )
        for slide, claim in report.get("review_claims", {}).items():
            cells = ", ".join(claim.get("cells", []))
            lines.append(
                f"Slide {slide} · "
                + claim["reason"].replace("_", " ")
                + (f" ({cells})" if cells else "")
            )
    if report.get("arithmetic"):
        lines.extend(["", "Arithmetic · slide.cell"])
        for rule in report["arithmetic"]:
            op = " + " if rule["operation"] == "sum" else " − "
            lines.append(
                f"Rule {rule['rule']} · {rule['status']} · {rule['target']} compared with "
                + op.join(rule["terms"])
            )
    if report.get("issues"):
        lines.extend(["", "Inspection findings"])
        for slide, issues in report["issues"].items():
            lines.append(f"Slide {slide} · " + ", ".join(issues))
    return "\n".join(lines)
