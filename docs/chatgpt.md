# Connect MicroManager to ChatGPT

[Office preview setup and tool access](source-preview.md) · [Photo quality study](photo-study.html)

The local document tools are available only over stdio. Keep private files and creation access off shared endpoints.

**Using the Codex CLI?** [Use the local setup](../README.md#codex). For ChatGPT web, you need a connection to a running server. This repository does not run a hosted endpoint for you.

## Private connection

If your workspace supports [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels), register a tunnel using the official instructions. Keep its credentials outside this repository. Choose one of two targets.

- **Review local decks** — Configure the tunnel client to launch the stdio command from [mcp.json](../configs/mcp.json). The folder belongs to the account running that client. Only enable this for trusted users who should have access to the review folder. A shared tunnel can expose results to other workspace users.
- **Model scoring only** — Run the following command on the machine running the tunnel client. Point the tunnel at `http://127.0.0.1:8000/mcp`. The HTTP profile has no deck tools.

```sh
uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/micromanager_pptx-0.1.1-py3-none-any.whl micromanager-pptx --http
```

## Add it in ChatGPT

1. Open Plugins. Select **+ → Add custom MCP server** if permitted by your account and workspace.
2. Name it MicroManager-PPTX. For a private connection choose **Tunnel** and select your tunnel. For a deployed service choose its HTTPS URL ending in `/mcp`.
3. Set authentication to match the connection, review the permissions and create the plugin. Inspect the discovered tools before installing.
4. In a new conversation mention the plugin and ask to run `micromanager_demo`. Expect a repair vote with a review recommendation. For stdio only, test a named deck in the tunnel host's folder.

A chat attachment is not automatically present in that folder. Never invent measurements for it. [Official connection steps](https://developers.openai.com/plugins/deploy/connect-chatgpt)

## For operators

The HTTP command binds to loopback only. For a private local transport test, use MCP Inspector on that machine. Use `--port 8100` if needed. This server has no built-in user authentication. Keep the loopback listener private. For a hosted service, use a trusted gateway with HTTPS, access controls, request limits and authentication appropriate to your users. Forward the upstream Host as `127.0.0.1:8000` and retain origin protection. Verify the connection after configuration. Do not proxy the file tools onto a public endpoint.

The local process reads the requested deck in memory. It returns structural data, never slide text or binary attachments. Deck filenames, counts, slide numbers, observation fields and tool outputs can enter the chat provider’s context. A remote scoring server receives the supplied observation. The MCP has no telemetry or conversation database. Model downloads contact Hugging Face with a fixed public file URL. GitHub, Python package indexes, clients, tunnel operators and gateways can log requests under their own policies. Keep sensitive observations out of untrusted deployments.

See the [distribution checklist](distribution.md) before submitting a plugin.
