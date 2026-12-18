"""Bounded, explicit photo previews. Never modify an input or replace embedded media."""

import io
import re
import time
from functools import lru_cache, wraps
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .artifact_policy import classify, describe, gate, reference_metrics, veto
from .assets import check_version, destination, source_data
from .lifecycle import digest, snapshot
from .local_quality import PIN as QUALITY_PIN
from .local_quality import local_restore, locate, require_support
from .picture_sources import DisplayTarget, NeedInput, Source, option
from .precision import detect, precision_restore
from .preview_jobs import submit
from .region_policy import ProtectedBox, adapt, protection
from .selective import evidence as spatial_evidence
from .selective import selective_restore
from .visual_actions import PicturePolicy, recommend_pictures

MODEL = "71428558d62b89dec693129a4237a0b1864148208ab75d81be99350f12012ac2"
TILE = 128


@lru_cache(maxsize=1)
def cpu():
    try:
        import onnxruntime as ort
    except ImportError:
        raise ValueError("Photo previews need the assets and onnx extras.") from None
    graph = Path(__file__).with_name("restoration.onnx").read_bytes()
    if digest(graph) != MODEL:
        raise ValueError("Photo model digest mismatch")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    return ort.InferenceSession(
        graph, sess_options=opts, providers=["CPUExecutionProvider"]
    )


def prepare(data, size):
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        if im.convert("RGBA").getchannel("A").getextrema() != (255, 255):
            raise ValueError("Transparent pictures require manual review")
        base = np.asarray(im.convert("RGB").resize(size, Image.Resampling.BICUBIC))
    h, w = base.shape[:2]
    plane = np.asarray(Image.fromarray(base).convert("L"))
    pad = np.pad(plane, ((2, 2 + (-h) % TILE), (2, 2 + (-w) % TILE)), mode="reflect")
    tiles = np.stack(
        [
            pad[i : i + 132, j : j + 132]
            for i in range(0, h, TILE)
            for j in range(0, w, TILE)
        ]
    )
    return base, tiles


def inference(tiles, channel=0):
    import numpy as np

    engine = cpu()
    out = []
    for tile in tiles:
        x = (tile.astype("f") - 128) / 16
        raw = engine.run(["detail"], {"features": x[None, None]})[0]
        if not np.isfinite(raw).all():
            raise ValueError("Invalid photo result")
        out.append(
            np.rint(
                np.clip((raw[0] if channel is None else raw[0, channel]) * 16, -24, 24)
            ).astype(np.int8)
        )
    return np.stack(out)


def reconstruct(base, tiles):
    import numpy as np

    h, w = base.shape[:2]
    grid = tiles.reshape((h + 127) // 128, (w + 127) // 128, 128, 128)
    delta = grid.transpose(0, 2, 1, 3).reshape(grid.shape[0] * 128, -1)[:h, :w]
    rgb = np.clip(base.astype(np.int16) + delta[:, :, None], 0, 255).astype(np.uint8)
    return rgb


def render(base, tiles):
    return encode(reconstruct(base, tiles))


def heads(base, values):
    return tuple(reconstruct(base, values[:, i]) for i in (0, 1))


class PreviewPolicy(PicturePolicy):
    """Optional pinned clean photograph aligned to the exact requested output."""

    reference: Source | None = None
    protect: list[ProtectedBox] = Field(default_factory=list, max_length=32)
    protected_logo: Source | None = None

    @model_validator(mode="after")
    def pinned_logo(self):
        if self.protected_logo and not self.protected_logo.sha256:
            raise ValueError("The logo sample requires its approved SHA-256")
        return self


def pixels(data):
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        if im.convert("RGBA").getchannel("A").getextrema() != (255, 255):
            raise ValueError("Reference must be opaque")
        return np.asarray(im.convert("RGB"))


def paired_retry(signals, defect, base, raw, native, protected, truth, baseline):
    """Try protected full-strength JPEG recovery with the same independent vetoes."""
    if defect["defect"] != "jpeg" or truth is None:
        return None
    candidate, regions = adapt(base, raw, native, 0, protected)
    decision = gate(signals, base, candidate, defect, 1)
    if not decision["accepted"]:
        return None
    score = reference_metrics(truth, candidate)
    decision = veto(decision, baseline, score)
    if not decision["accepted"]:
        return None
    decision.update(basis="paired", baseline=baseline, candidate=score)
    return candidate, regions, decision


def encode(rgb):
    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG", compress_level=2)
    return buf.getvalue()


def raw_preview(backend, expected, base, tiles, channel):
    """An explicit driver request must run on that driver or fail."""
    device = backend
    route = {"basis": "explicit"}
    if backend == "auto":
        try:
            from ._photo_lab import auto_device

            device, route = auto_device(
                len(tiles), expected, bool(cpu.cache_info().currsize)
            )
        except (ImportError, OSError, ValueError, RuntimeError):
            device, route = "cpu", {"basis": "no_local_calibration"}
    if device != "cpu":
        try:
            from ._photo_lab import accelerate
        except ImportError:
            if backend != "auto":
                raise ValueError(
                    "Requested photo driver is unavailable. Choose CPU or install a local driver."
                ) from None
            route.update(fallback="driver_unavailable")
        else:
            try:
                return accelerate(device, base, tiles, channel), device, route
            except (OSError, RuntimeError, TimeoutError, ValueError):
                if backend != "auto":
                    raise
                route.update(fallback="driver_failed", failed_device=device)
    values = inference(tiles, channel)
    return (
        (heads(base, values) if channel is None else render(base, values)),
        "cpu",
        route,
    )


def selective_release(decision, *, paired):
    """Hold a proposed deblocking edit until a clean reference validates it."""
    if not paired and decision["accepted"] and decision["reason"] == "jpeg_grid":
        return dict(decision, accepted=False, reason="jpeg_requires_reference")
    return decision


def preview_photo(
    source: str,
    expected_sha256: str,
    display: DisplayTarget,
    policies: list[PreviewPolicy],
    prefix: str,
    expected_count: int,
    compare: bool = False,
    min_ppi: int = 1,
    backend: Literal["auto", "cpu", "gpu", "npu", "ncs1", "ncs2", "dual"] = "auto",
    expected_previews: int = 1,
    method: Literal["regional", "local", "selective", "precision"] = "regional",
    wait_ms: int | None = None,
) -> dict[str, object]:
    """Create new local PNG previews of explicitly approved photographs from an audited PPTX, DOCX or PDF. Supply a plain filename, its SHA-256, expected_count, 1-4 photo policies with allow_enhance true, display and a new simple prefix. Rejects uncertain or likely harmful previews. Optional reference requires a pinned, aligned clean target. Skips adequate and resizable images. Never modifies documents. Use method=local to detect defects per region and estimate improvement without a reference. Without a reference, local mode requires support from at least two blur or mixed regions covering half the grid. Experimental method=selective adds a second check for isolated blur and JPEG blocking when local support is weak. Selective deblocking requires a clean reference. Experimental method=precision checks JPEG seams without a reference and tightens blur masks. For recoverable jobs set wait_ms from 0 to 20000. The MCP defaults to 15000. On pending or lost responses repeat the same call with the same prefix, only changing wait_ms. A recovered result reports zero new writes. Default regional uses the whole-photo decision. Use protect for normalized regions or protected_logo for a pinned sample. Automatic region detection is best effort. Auto uses the local CPU without a calibrated driver. expected_previews estimates similar work in this session, never schedules extra previews. Other backends need an installed local driver. compare requests the separately installed local research benchmark, only for its registered fixtures."""
    params = locals().copy()
    params.pop("wait_ms")
    if wait_ms is None and method != "precision":
        return _run_preview(**params)
    return submit(
        _run_preview,
        params,
        15000 if wait_ms is None else wait_ms,
        MODEL + QUALITY_PIN + "precision-v2",
    )


@wraps(preview_photo)
def managed_preview(**kwargs):
    """Give MCP clients bounded waits for all preview methods."""
    if kwargs.get("wait_ms") is None:
        kwargs["wait_ms"] = 15000
    return preview_photo(**kwargs)


def _run_preview(
    source: str,
    expected_sha256: str,
    display: DisplayTarget,
    policies: list[PreviewPolicy],
    prefix: str,
    expected_count: int,
    compare: bool = False,
    min_ppi: int = 1,
    backend: Literal["auto", "cpu", "gpu", "npu", "ncs1", "ncs2", "dual"] = "auto",
    expected_previews: int = 1,
    method: Literal["regional", "local", "selective", "precision"] = "regional",
) -> dict[str, object]:
    requested = time.perf_counter()
    if method not in ("regional", "local", "selective", "precision"):
        raise ValueError("Choose precision, selective, local or regional photo review")
    if type(expected_previews) is not int or not 1 <= expected_previews <= 1024:
        raise ValueError("Estimate between 1 and 1024 previews")
    if backend not in ("auto", "cpu", "gpu", "npu", "ncs1", "ncs2", "dual") or (
        compare and backend not in ("auto", "cpu")
    ):
        raise ValueError("Choose one device or the comparison mode")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", prefix):
        raise ValueError("Choose a simple new preview prefix")
    if not 1 <= len(policies) <= 4 or any(
        p.kind != "photo" or not p.allow_enhance for p in policies
    ):
        raise ValueError("Explicitly approve one to four confirmed photographs")
    if not 1 <= expected_count <= 128 or not re.fullmatch(
        r"[a-fA-F0-9]{64}", expected_sha256
    ):
        raise ValueError("Supply the audited source hash and count")
    targets = {p.position: destination(f"{prefix}-{p.position}.png") for p in policies}
    data = source_data(source)
    pin = digest(data)
    if pin != expected_sha256.lower():
        raise ValueError("Source changed since audit")
    advice = recommend_pictures(source, [display], policies, expected_count, min_ppi)
    check_version(source, data)
    if advice["sha256"] != pin:
        raise ValueError("Document changed during review")
    results = []
    report = {
        "sha256": pin,
        "writes": 0,
        "status": "review",
        "results": results,
        "model_sha256": MODEL,
        "method": method,
        **(
            {"quality_sha256": QUALITY_PIN}
            if method in ("local", "selective", "precision")
            else {}
        ),
        "limits": "Preview only. Check fine details and compression artifacts against the original. JPEG artifacts may get worse.",
    }
    if "recommendations" not in advice:
        return {
            **report,
            "action": "flag",
            "reason": advice.get("reason", "Review required"),
        }
    pending = []
    reference_pins = {}

    def pinned_sample(src):
        if not src.sha256:
            raise ValueError("The reference must have an approved SHA-256")
        try:
            other = option(src)
        except NeedInput:
            raise ValueError("Reference changed or unavailable") from None
        approved = other.record["source_sha256"]
        if reference_pins.setdefault(src.file, approved) != approved:
            raise ValueError("Reference changed during preview")
        return other.picture.data

    for policy in policies:
        i = policy.position
        item = advice["recommendations"][i - 1].copy()
        results.append(item)
        eligible = item["action"] == "enhance"
        # An opted-in local examination can revisit a whole-image classification.
        # Geometry, duplicates, placement or missing evidence must still stop the operation.
        if (
            method in ("local", "selective", "precision")
            and item["action"] == "flag"
            and item.get("reason") == "no_clear_defect"
            and item.get("required_pixels")
        ):
            item.update(action="enhance", review_enhancement=True)
            item.pop("reason", None)
            eligible = True
        # Counterfactuals are restricted to the exact registered research fixtures.
        if not eligible and not (
            compare and item["action"] == "flag" and item.get("required_pixels")
        ):
            continue
        w, h = item["required_pixels"]
        if min(w, h) < 16 or max(w, h) > 1024 or w * h > 1024 * 1024:
            item.update(
                action="flag", reason="Preview limited to 16–1024 pixels per side"
            )
            continue
        try:
            photo = option(Source(file=source, picture=i, sha256=pin)).picture
        except NeedInput:
            item.update(action="flag", reason="Original unavailable or unsafe")
            continue
        ratio = min(photo.width / w, photo.height / h)
        if not 0.65 <= ratio < 1 - policy.max_shrink - 1e-6:
            item.update(action="flag", reason="Check the scale and resize allowance")
            continue
        if policy.alternative:
            item.update(action="flag", reason="Resolve the approved alternative first")
            continue
        start = time.perf_counter()
        base, tiles = prepare(photo.data, (w, h))
        from PIL import Image

        with Image.open(io.BytesIO(photo.data), formats=["PNG"]) as im:
            signals = describe(im)
            native = im.convert("RGB")
        defect = classify(signals)
        if defect != item.get("artifact"):
            raise ValueError("The source classification changed")
        channel = int(defect["defect"] == "jpeg")
        item["candidate"] = "jpeg" if channel else "detail"
        logo = getattr(policy, "protected_logo", None)
        logo_bytes = pinned_sample(logo) if logo else None
        mask_start = time.perf_counter()
        protected = protection(base, getattr(policy, "protect", []), logo_bytes)
        item["mask_ms"] = round((time.perf_counter() - mask_start) * 1000, 3)
        locations = maps = None
        if method in ("local", "selective", "precision"):
            item["candidate"] = method
            tick = time.perf_counter()
            locations = locate(native, w, h)
            if method == "precision":
                maps = detect(native, w, h)
            elif method == "selective":
                maps = spatial_evidence(native, w, h)
            item["detect_ms"] = round((time.perf_counter() - tick) * 1000, 3)

        ref = getattr(policy, "reference", None)

        def refine(
            data,
            base=base,
            native=native,
            channel=channel,
            protected=protected,
            locations=locations,
            maps=maps,
            unpaired=ref is None or compare,
        ):
            if method == "precision":
                adjusted, info, decision = precision_restore(
                    base, data, locations, protected, maps
                )
                if unpaired:
                    decision = selective_release(decision, paired=False)
                return encode(adjusted), info, decision
            if method == "selective":
                adjusted, info, decision = selective_restore(
                    base, data, locations, protected, maps
                )
                return encode(adjusted), info, decision
            if locations is not None:
                adjusted, info, decision = local_restore(
                    base, data, locations, protected
                )
                if unpaired:
                    decision = require_support(decision, info)
                return encode(adjusted), info, decision
            adjusted, info = adapt(base, pixels(data), native, channel, protected)
            return encode(adjusted), info, None

        if compare:
            try:
                from ._photo_lab import benchmark
            except ImportError:
                raise ValueError("No local photo benchmark installed") from None
            png, item["comparison"] = benchmark(
                pin, i, base, tiles, signals, defect, channel, eligible, refine, method
            )
            item.update(runtime="cpu", regions=item["comparison"].pop("regions"))
            decision = item["comparison"].pop("decision")
        else:
            raw, item["runtime"], item["routing"] = raw_preview(
                backend,
                expected_previews,
                base,
                tiles,
                None if method in ("local", "selective", "precision") else channel,
            )
            png, item["regions"], decision = refine(raw)
        result = pixels(png)
        if decision is None:
            decision = gate(signals, base, result, defect, channel)
        if not eligible:
            decision.update(accepted=False, reason="placement_review")
        decision.setdefault("basis", "predicted")
        if ref:
            truth = pixels(pinned_sample(ref))
            baseline = reference_metrics(truth, base)
            candidate = reference_metrics(truth, result)
            decision = veto(decision, baseline, candidate)
            decision.update(basis="paired", baseline=baseline, candidate=candidate)
            if (
                method == "regional"
                and not compare
                and eligible
                and channel
                and not decision["accepted"]
            ):
                retry = paired_retry(
                    signals,
                    defect,
                    base,
                    pixels(raw),
                    native,
                    protected,
                    truth,
                    baseline,
                )
                if retry is not None:
                    item["regional_rejection"] = decision["reason"]
                    replacement, item["regions"], decision = retry
                    png = encode(replacement)
                    item["strength"] = "fixed_protected"
        if compare:
            evidence = item["comparison"]
            decision = veto(decision, evidence["baseline"], evidence["cpu_candidate"])
            decision["basis"] = "paired_benchmark"
        if method in ("selective", "precision"):
            decision = selective_release(decision, paired=ref is not None or compare)
        item["quality"] = decision
        item["analysis_ms"] = round((time.perf_counter() - start) * 1000, 3)
        if not decision["accepted"]:
            item.update(action="flag", reason=decision["reason"], rejected=True)
            item.pop("review_enhancement", None)
            continue
        item.update(
            preview_ms=round((time.perf_counter() - start) * 1000, 3),
            preview_sha256=digest(png),
        )
        pending.append((targets[i], png, item))
    check_version(source, data)
    for name, expected in reference_pins.items():
        if digest(snapshot(targets[policies[0].position].parent, name)) != expected:
            raise ValueError("Reference changed during preview")
    for target, png, item in pending:
        with target.open("xb") as f:
            f.write(png)
        if snapshot(target.parent, target.name) != png:
            raise ValueError("Preview changed after write")
        item["preview"] = target.name
        report["writes"] += 1
    check_version(source, data)
    report["elapsed_ms"] = round((time.perf_counter() - requested) * 1000, 3)
    return report
