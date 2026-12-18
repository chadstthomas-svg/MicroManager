"""One local PowerPoint operation per approved, ordered brief."""

import json
import os
from typing import Literal

from .asset_routing import route
from .asset_writer import write_pages
from .assets import _local_images, _worker, destination, source_data
from .brief_route import select_profile
from .data_brief import BriefSlide, arrange
from .decks import folder, validate_filename
from .enterprise_brief import EnterpriseSlide, disputed_cells, plan_enterprise
from .lifecycle import digest, publish_copy, snapshot


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate key")
    return dict(pairs)


def _read_brief(name):
    if not name.lower().endswith(".json"):
        raise ValueError("Use the approved local JSON filename")
    data = snapshot(folder(), name)
    try:
        if len(data) > 256 * 1024:
            raise ValueError()
        rows = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique)
        enterprise = isinstance(rows, dict)
        partial = False
        if enterprise:
            if select_profile(rows, approved=True) != "enterprise":
                raise ValueError()
            partial = rows.get("partial_copy", False)
            rows = rows["slides"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 30:
            raise ValueError()
        slides = []
        for row in rows:
            if not isinstance(row, dict) or (
                not enterprise
                and row.keys()
                - {
                    "title",
                    "body",
                    "images",
                    "chart",
                    "table",
                }
            ):
                raise ValueError()
            slide = (EnterpriseSlide if enterprise else BriefSlide).model_validate(row)
            if (
                not slide.title.strip()
                or len(slide.images) > 1
                or any("\n" in s or "\r" in s for s in [slide.title, slide.body])
            ):
                raise ValueError()
            slides.append(slide)
        return data, slides, enterprise, partial
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            "Check the ordered slides, labels, chart values and rectangular tables. Use separate picture and data slides."
        ) from exc


def powerpoint_task(
    action: Literal["verify", "create", "repair"],
    brief: str,
    source: str | None = None,
    filename: str | None = None,
    keep_original_pngs: bool = False,
    expected_sha256: str | None = None,
) -> dict[str, object]:
    """Use first for approved 16:9 all-visible arrays or enterprise-v1 briefs. Create needs a new filename, verify needs source, repair needs both. Retain PNG metadata only with approval. Report only fixed entries by slide and layer. Visibility entries in fixed name the final state. A partial copy requires review of issues. Stop on verified or unchanged."""
    if (
        action not in ("create", "verify", "repair")
        or (source is not None) != (action != "create")
        or (filename is not None) != (action != "verify")
    ):
        raise ValueError(
            "Use source for verify/repair and a new filename for create/repair."
        )
    if filename is not None:
        validate_filename(filename)
    path = destination(filename) if filename is not None else None
    if source is not None:
        validate_filename(source)
    raw = source_data(source) if source is not None else None
    if expected_sha256 is not None and (raw is None or digest(raw) != expected_sha256):
        raise ValueError("Stale source. Review the new version.")
    approved, slides, enterprise, partial = _read_brief(brief)
    unresolved = plan_enterprise(slides, action) if enterprise else {}
    conflicts = disputed_cells(
        slides,
        unresolved,
        include_values=os.getenv("MICROMANAGER_REVIEW_VALUES") == "1",
    )
    if unresolved and not (partial and action == "repair"):
        return {
            "status": "review",
            "issues": unresolved,
            "brief_conflicts": conflicts,
            "writes": 0,
            "next": "review_flagged",
        }
    names = [name for s in slides for name in s.images]
    pictures, hashes = _local_images(names, keep_png=keep_original_pngs)
    images = list(pictures)
    layouts = {}
    if raw is None:
        plan, pages = route("pptx", None, slides, pictures)
        if plan["status"] != "ready":
            return {
                "status": "review",
                "writes": 0,
                "issues": plan.get("issues", [])[:8],
                "next": "revise_layout",
            }
        rejected = arrange(pages)
        if rejected:
            return {
                "status": "review",
                "writes": 0,
                "issues": rejected,
                "next": "revise_layout",
            }
        if enterprise:
            layouts = {
                n: page["arrangement"]
                for n, (page, _) in enumerate(pages, 1)
                if "arrangement" in page
            }
        deck = write_pages("pptx", pages)
    else:
        deck = raw
    if len(deck) > 32 * 1024**2:
        raise ValueError("Deck exceeds 32 MiB")
    specs = [
        {
            "title": s.title,
            "body": s.body,
            "table": s.table,
            "chart": s.chart.model_dump() if s.chart else None,
            "image": images.index(s.images[0]) if s.images else None,
        }
        for s in slides
    ]
    blobs = [pictures[n].data for n in images]
    if enterprise:
        for n, (spec, slide) in enumerate(zip(specs, slides, strict=True), 1):
            spec["visibility"] = slide.visibility
            spec["preserve_body"] = (
                raw is not None and "body" not in slide.model_fields_set
            )
            spec["locked"] = n in unresolved
    header = {
        "action": action,
        "slides": specs,
        "size": len(deck),
        "pictures": list(map(len, blobs)),
        "hashes": [hashes[n] for n in images],
    }
    packet = b"".join(
        [json.dumps(header, ensure_ascii=False).encode(), b"\n", deck, *blobs]
    )
    result, amended = _worker(packet, "repair-brief", 0)
    # Legacy arrays report the original issue. Enterprise repairs state the outcome.
    if enterprise and result.get("fixed"):
        states = {"hidden": "slide_now_visible", "exposed": "slide_now_hidden"}
        result["fixed"] = {
            k: [states.get(entry, entry) for entry in entries]
            for k, entries in result["fixed"].items()
        }
    if layouts:
        result["layouts"] = layouts
    if unresolved:
        for k, flags in unresolved.items():
            result.setdefault("issues", {}).setdefault(str(k), []).extend(flags)
        result["brief_conflicts"] = conflicts
        result["next"] = "review_flagged"
        if result["status"] == "unchanged":
            result["status"] = "review"

    def unchanged():
        if (
            (raw is not None and source_data(source) != raw)
            or snapshot(folder(), brief) != approved
            or any(digest(snapshot(folder(), n)) != h for n, h in hashes.items())
        ):
            raise ValueError("Inputs changed. Review again.")

    unchanged()
    result["writes"] = 0
    if raw is not None:
        result["source_sha256"] = digest(raw)
    if result["status"] != "verified" or path is None:
        return result
    output = deck if raw is None else amended
    if not output or len(output) > 32 * 1024**2:
        raise ValueError("No verified copy available")
    publish_copy(path, output, unchanged)
    unchanged()
    result.update(
        writes=1,
        filename=path.name,
        sha256=digest(output),
    )
    if unresolved:
        result["status"] = "partial"
    return result
