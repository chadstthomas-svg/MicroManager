import json
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_preview_clients_target_the_packaged_wheel(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
        version = project["version"]
        manifest = json.loads((ROOT / "manifest.json").read_bytes())
        self.assertEqual(manifest["version"], version)
        wheel = (
            f"{project['urls']['Homepage']}/releases/download/v{version}/"
            f"micromanager_pptx-{version}-py3-none-any.whl"
        )
        configs = ROOT / "configs"
        settings = json.loads((configs / "preview.json").read_bytes())
        codex = tomllib.loads((configs / "preview.toml").read_text("utf-8"))
        clients = {
            "preview.json": settings["mcpServers"]["micromanager"],
            "preview.toml": codex["mcp_servers"]["micromanager"],
        }
        for name, client in clients.items():
            with self.subTest(config=name):
                self.assertEqual(client["command"], "uvx")
                args = client["args"]
                self.assertEqual(args[args.index("--from") + 1], wheel)
                self.assertEqual(args[-1], "micromanager")
