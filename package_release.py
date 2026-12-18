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
            "micromanager_pptx/__init__.py",
            "micromanager_pptx/assets.py",
            "micromanager_pptx/asset_changes.py",
            "micromanager_pptx/asset_layout.py",
            "micromanager_pptx/asset_routing.py",
            "micromanager_pptx/asset_portability.py",
            "micromanager_pptx/asset_repair.py",
            "micromanager_pptx/picture_quality.py",
            "micromanager_pptx/visual_actions.py",
            "micromanager_pptx/visual_features.py",
            "micromanager_pptx/visual_weights.json",
            "micromanager_pptx/photo_preview.py",
            "micromanager_pptx/restoration.onnx",
            "micromanager_pptx/artifact_policy.py",
            "micromanager_pptx/artifact_trees.json",
            "micromanager_pptx/region_policy.py",
            "micromanager_pptx/local_quality.py",
            "micromanager_pptx/selective.py",
            "micromanager_pptx/precision.py",
            "micromanager_pptx/preview_jobs.py",
            "micromanager_pptx/local_trees.json",
            "micromanager_pptx/quality_features.py",
            "micromanager_pptx/region_strength.json",
            "micromanager_pptx/picture_sources.py",
            "micromanager_pptx/web_image.py",
            "micromanager_pptx/composition.py",
            "micromanager_pptx/layout_rank.py",
            "micromanager_pptx/asset_writer.py",
            "micromanager_pptx/slides.py",
            "micromanager_pptx/slide_render.py",
            "micromanager_pptx/slide_writer.py",
            "micromanager_pptx/slide_observer.py",
            "micromanager_pptx/decks.py",
            "micromanager_pptx/router.py",
            "micromanager_pptx/model.py",
            "micromanager_pptx/lifecycle.py",
            "micromanager_pptx/reader.py",
            "micromanager_pptx/documents.py",
            "micromanager_pptx/backends.py",
            "micromanager_pptx/hub.py",
            "micromanager_pptx/suite.py",
            "micromanager_pptx/policy.py",
            "micromanager_pptx/pins.json",
            "micromanager_pptx/example.json",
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
