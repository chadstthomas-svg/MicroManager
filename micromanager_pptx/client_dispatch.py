"""Small host adapters for already-connected, dedicated app-server sessions.

The caller owns RPC ids, timeouts, session permissions and optional model turns.
Never hand an arbitrary tool name or arbitrary model text to either adapter.
"""

from uuid import uuid4

from .delivery import TOOL, URI, verify_delivery


def _text(result):
    blocks = result.get("content", [])
    if result.get("isError") or len(blocks) != 1 or blocks[0].get("type") != "text":
        raise ValueError("No verified host response. Check the working folder.")
    return blocks[0]["text"]


def _codex(rpc, thread_id, tool, arguments):
    """Use the thread's registered local server without starting a model turn."""
    result = rpc(
        "mcpServer/tool/call",
        {
            "threadId": thread_id,
            "server": "micromanager",
            "tool": tool,
            "arguments": arguments,
        },
    )
    return _text(result)


def _zcode(rpc, session_id, workspace, owner_id, tool, uri, arguments):
    """Open the local receipt resource and close just this host's app instance."""
    context = {
        "sessionId": session_id,
        "workspace": workspace,
        "pluginId": "micromanager",
        "serverName": "micromanager",
    }
    instance = rpc(
        "mcp/uiOpenInstance",
        {
            **context,
            "resourceUri": uri,
            "ownerWebContentsId": owner_id,
            "scopeId": uuid4().hex,
        },
    )
    try:
        result = rpc(
            "mcp/uiCallTool",
            {
                **context,
                "instance": instance,
                "toolName": tool,
                "callId": uuid4().hex,
                "arguments": arguments,
            },
        )
        return _text(result)
    finally:
        rpc("mcp/uiCloseInstance", {**context, "instance": instance})


def codex_delivery(rpc, thread_id, batch, root):
    return verify_delivery(_codex(rpc, thread_id, TOOL, {}), batch, root)


def zcode_delivery(rpc, session_id, workspace, owner_id, batch, root):
    return verify_delivery(
        _zcode(rpc, session_id, workspace, owner_id, TOOL, URI, {}), batch, root
    )


def _verified(raw, plan, root, selection):
    from .portfolio_intake import Portfolio

    if isinstance(plan, Portfolio):
        from .portfolio_delivery import verify_files

        return verify_files(raw, plan, root, selection or "{}")
    from .file_delivery import verify_files

    return verify_files(raw, plan, root, selection)


def codex_files(rpc, thread_id, plan, root, selection=""):
    from . import file_delivery as files

    raw = _codex(rpc, thread_id, files.TOOL, {"selection": selection})
    return _verified(raw, plan, root, selection)


def zcode_files(rpc, session_id, workspace, owner_id, plan, root, selection=""):
    from . import file_delivery as files

    raw = _zcode(
        rpc,
        session_id,
        workspace,
        owner_id,
        files.TOOL,
        files.URI,
        {"selection": selection},
    )
    return _verified(raw, plan, root, selection)


def codex_audit(rpc, thread_id, plan, root, selection="{}"):
    from . import audit_delivery as audit

    raw = _codex(rpc, thread_id, audit.TOOL, {"selection": selection})
    return audit.verify(raw, plan, root, selection)


def zcode_audit(rpc, session_id, workspace, owner_id, plan, root, selection="{}"):
    from . import audit_delivery as audit

    raw = _zcode(
        rpc,
        session_id,
        workspace,
        owner_id,
        audit.TOOL,
        audit.URI,
        {"selection": selection},
    )
    return audit.verify(raw, plan, root, selection)


def codex_governed(rpc, thread_id, gate, selection="{}"):
    from . import audit_delivery as audit

    return gate.verify(
        _codex(rpc, thread_id, audit.TOOL, {"selection": selection}), selection
    )


def zcode_governed(rpc, session_id, workspace, owner_id, gate, selection="{}"):
    from . import audit_delivery as audit

    raw = _zcode(
        rpc,
        session_id,
        workspace,
        owner_id,
        audit.TOOL,
        audit.URI,
        {"selection": selection},
    )
    return gate.verify(raw, selection)


def codex_integrity(
    rpc, thread_id, gate, action="preview", selection="{}", preview="", expected=""
):
    from .integrity import TOOL

    args = {
        "selection": selection,
        "action": action,
        "preview": preview,
        "expected": expected,
    }
    return gate.accept(_codex(rpc, thread_id, TOOL, args), **args)


def zcode_integrity(
    rpc,
    session_id,
    workspace,
    owner_id,
    gate,
    action="preview",
    selection="{}",
    preview="",
    expected="",
):
    from .integrity import TOOL, URI

    args = {
        "selection": selection,
        "action": action,
        "preview": preview,
        "expected": expected,
    }
    return gate.accept(
        _zcode(rpc, session_id, workspace, owner_id, TOOL, URI, args), **args
    )
