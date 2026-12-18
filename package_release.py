"""Build public artifacts from explicit file lists. Never copy weights, decks or credentials."""

import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

OUT = Path(os.getenv("MICROMANAGER_DIST", "dist"))
OUT.mkdir(exist_ok=True)
name = "micromanager-pptx"
version = json.loads(Path("manifest.json").read_text())["version"]
release = (
    f"https://github.com/chadstthomas-svg/MicroManager/releases/download/v{version}/"
)
wheel = OUT / f"micromanager_pptx-{version}-py3-none-any.whl"
skills = Path("plugins") / name / "skills"


def package(filename, files):
    path = OUT / filename
    with ZipFile(path, "w") as archive:
        for source, dest in sorted(files):
            info = ZipInfo(dest)
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, source.read_bytes())
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Every module and data file the package ships, enumerated explicitly so the
# bundle can never pick up decks, weights or credentials by accident.
MODULES = [
    "micromanager_pptx/__init__.py",
    "micromanager_pptx/adaptive.py",
    "micromanager_pptx/artifact_policy.py",
    "micromanager_pptx/artifact_trees.json",
    "micromanager_pptx/asset_changes.py",
    "micromanager_pptx/asset_layout.py",
    "micromanager_pptx/asset_portability.py",
    "micromanager_pptx/asset_repair.py",
    "micromanager_pptx/asset_routing.py",
    "micromanager_pptx/asset_writer.py",
    "micromanager_pptx/assets.py",
    "micromanager_pptx/audit_delivery.py",
    "micromanager_pptx/audit_rules.py",
    "micromanager_pptx/audit_worker.py",
    "micromanager_pptx/backends.py",
    "micromanager_pptx/book_worker.py",
    "micromanager_pptx/brief_route.py",
    "micromanager_pptx/brief_worker.py",
    "micromanager_pptx/client_dispatch.py",
    "micromanager_pptx/composition.py",
    "micromanager_pptx/copy_transaction.py",
    "micromanager_pptx/data_brief.py",
    "micromanager_pptx/data_worker.py",
    "micromanager_pptx/decks.py",
    "micromanager_pptx/delivery.py",
    "micromanager_pptx/detail.onnx",
    "micromanager_pptx/documents.py",
    "micromanager_pptx/enterprise_brief.py",
    "micromanager_pptx/example.json",
    "micromanager_pptx/file_delivery.py",
    "micromanager_pptx/file_intake.py",
    "micromanager_pptx/file_worker.py",
    "micromanager_pptx/governance.py",
    "micromanager_pptx/governed_delivery.py",
    "micromanager_pptx/governed_log.py",
    "micromanager_pptx/hub.py",
    "micromanager_pptx/integrity.py",
    "micromanager_pptx/layout_rank.py",
    "micromanager_pptx/lifecycle.py",
    "micromanager_pptx/local_quality.py",
    "micromanager_pptx/local_trees.json",
    "micromanager_pptx/model.py",
    "micromanager_pptx/photo_preview.py",
    "micromanager_pptx/picture_quality.py",
    "micromanager_pptx/picture_sources.py",
    "micromanager_pptx/pins.json",
    "micromanager_pptx/policy.py",
    "micromanager_pptx/portfolio_delivery.py",
    "micromanager_pptx/portfolio_intake.py",
    "micromanager_pptx/powerpoint_task.py",
    "micromanager_pptx/precision.py",
    "micromanager_pptx/preview_jobs.py",
    "micromanager_pptx/quality_features.py",
    "micromanager_pptx/reader.py",
    "micromanager_pptx/recalculate.mjs",
    "micromanager_pptx/reconcile.py",
    "micromanager_pptx/region_policy.py",
    "micromanager_pptx/region_strength.json",
    "micromanager_pptx/restoration.onnx",
    "micromanager_pptx/router.py",
    "micromanager_pptx/selective.py",
    "micromanager_pptx/slide_observer.py",
    "micromanager_pptx/slide_render.py",
    "micromanager_pptx/slide_writer.py",
    "micromanager_pptx/slides.py",
    "micromanager_pptx/source_receipt.py",
    "micromanager_pptx/source_rules.py",
    "micromanager_pptx/source_task.py",
    "micromanager_pptx/source_worker.py",
    "micromanager_pptx/suite.py",
    "micromanager_pptx/visual_actions.py",
    "micromanager_pptx/visual_features.py",
    "micromanager_pptx/visual_weights.json",
    "micromanager_pptx/web_image.py",
    "micromanager_pptx/workbook_gate.py",
    "micromanager_pptx/workbook_language.py",
    "micromanager_pptx/workbook_plan.py",
]

for entry in MODULES:
    assert Path(entry).is_file(), f"missing from package_release list: {entry}"
on_disk = sorted(p.name for p in Path("micromanager_pptx").iterdir() if p.is_file())
listed = sorted(entry.rsplit("/", 1)[1] for entry in MODULES)
assert on_disk == listed, f"package_release list drifted: {set(on_disk) ^ set(listed)}"

common = [(Path("LICENSE"), "LICENSE")]
bundle = package(
    name + ".mcpb",
    common
    + [
        (Path(p), p)
        for p in [
            "launch.py",
            "manifest.json",
            "uv.lock",
            "pyproject.toml",
            *MODULES,
        ]
    ],
)
skillzip = package(
    "skills.zip",
    common
    + [
        (p, p.relative_to(skills).as_posix())
        for pattern in ("*/SKILL.md", "*/agents/openai.yaml")
        for p in skills.glob(pattern)
    ],
)
configs = package(
    "configs.zip",
    common
    + [
        (p, p.name) for p in Path("configs").iterdir() if p.suffix in (".toml", ".json")
    ],
)
metadata = OUT / "server.json"
metadata.write_text(
    json.dumps(
        {
            "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
            "name": "io.github.chadstthomas-svg/micromanager-pptx",
            "title": "MicroManager for Office",
            "description": "Inspect Office files locally and score measured changes and policy evidence.",
            "version": version,
            "repository": {
                "url": "https://github.com/chadstthomas-svg/MicroManager",
                "source": "github",
            },
            "packages": [
                {
                    "registryType": "mcpb",
                    "identifier": release + bundle.name,
                    "fileSha256": digest(bundle),
                    "transport": {"type": "stdio"},
                }
            ],
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
(OUT / "SHA256SUMS").write_text(
    "".join(
        f"{digest(p)}  {p.name}\n" for p in (wheel, bundle, skillzip, configs, metadata)
    ),
    encoding="utf-8",
)
