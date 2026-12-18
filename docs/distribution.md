# Distribution and marketplace checklist

[Office preview setup and tool access](source-preview.md) · [Photo quality study](photo-study.html)

[Office v0.2.0rc2](https://github.com/chadstthomas-svg/MicroManager/releases/tag/v0.2.0rc2) is a GitHub prerelease. [PowerPoint v0.1.1](https://github.com/chadstthomas-svg/MicroManager/releases/tag/v0.1.1) remains stable. Preserve existing wheels, model pins and tags.

The [release settings ZIP](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/configs.zip) includes the corrected rc2 preview URLs from main. The automatic source archives at the tag still contain rc1 preview URLs. To reproduce the settings ZIP, copy `preview.json` and `preview.toml` from that release into `configs/` before packaging. Keep LF line endings.

GitHub Releases distributes the MCP, configuration and skills. [Hugging Face](https://huggingface.co/tablinum) hosts the five model repositories. The [Office preview](cookbook.md) pins model revisions and digests. Use preview.json or preview.toml from the settings ZIP for Office. The original plugin and remaining configurations use stable PowerPoint. A public GitHub release does not imply acceptance into a directory.

| Channel | Route |
| --- | --- |
| Claude Code | [The repository marketplace](../.claude-plugin/marketplace.json) is installable directly. For separate Anthropic directory review, use the [developer portal](https://claude.ai/directory/manage) with the plugin under `plugins/micromanager-pptx`. Check eligibility and current directory rules. [Marketplace guide](https://code.claude.com/docs/en/plugins/create-marketplace) |
| MCP Registry | Use the GitHub release MCPB and generated `server.json`. The namespace is `io.github.chadstthomas-svg/micromanager-pptx`. Authenticate as the repository owner with `mcp-publisher login github`. Verify the release URL and digest before `mcp-publisher publish` from the metadata folder. This publishes registry metadata separately. [Quickstart](https://modelcontextprotocol.io/registry/quickstart) · [Package types](https://modelcontextprotocol.io/registry/package-types) |
| ChatGPT and Codex plugin directory | For web distribution, deploy a stable public Streamable HTTP service, complete the plugin package with its real endpoint, privacy information and review examples, verify publisher identity and [submit for review](https://developers.openai.com/plugins/deploy/submission). A private tunnel is for testing. [Desktop-only local MCP submissions](https://developers.openai.com/plugins/deploy/desktop-only) require partner approval and bundled dependencies. |
| OpenCode, ZCode, VS Code and compatible clients | Share [client settings](../configs) and the standalone skills. Confirm each host's catalog requirements before advertising a listing. |

## Rebuild and verify

From a clean checkout with uv installed, run the following. Tests fetch the public tree unless `MICROMANAGER_MODEL` points to a verified local file.

```sh
uv sync --link-mode copy --frozen
uv run --frozen python -m unittest discover -s tests -v
uv run --frozen micromanager-pptx --demo
uv build --wheel
uv run --frozen python package_release.py
npx --yes @anthropic-ai/mcpb@2.1.2 validate manifest.json
claude plugin validate ./.claude-plugin/marketplace.json --strict
claude plugin validate ./plugins/micromanager-pptx --profile directory
```

The packager writes a UV bundle, skills ZIP, client settings ZIP, registry metadata and checksums in `dist/`. Before uploading, extract the settings ZIP and confirm that both preview files point to the new wheel. Match the bundle digest to `server.json`. Upload all six files together under the matching GitHub tag. For a new version update manifest versions, wheel URLs, docs and lockfile together. If the model changes, update and test its SHA-256 pin against the corresponding Hub artifact before release. Preserve prior revisions for existing clients.

Verify an anonymous demo from the actual wheel URL. Test a clean skill install, a harmless two-deck comparison, an invalid filename and an observation with missing source. Inspect the HTTP tool list and ensure it contains only the demo and scorer. Run a negative prompt such as “Write a birthday card” and verify no presentation tools are needed. Check client policies and licensing before submitting to each catalog.
