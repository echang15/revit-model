"""Persistent MCP client for the Revit Model MCP server.

The server command and env are read at runtime from Claude Code's config
(~/.claude.json, mcpServers["revit-model-mcp"]) so nothing is copied here.
Override with REVIT_MCP_COMMAND if needed.
"""
import asyncio
import json
import os
import pathlib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class RevitError(Exception):
    pass


def _server_params() -> StdioServerParameters:
    env = dict(os.environ)
    command = os.environ.get("REVIT_MCP_COMMAND")
    args: list[str] = []
    if not command:
        cfg_file = pathlib.Path.home() / ".claude.json"
        cfg = json.loads(cfg_file.read_text(encoding="utf-8")).get("mcpServers", {}).get("revit-model-mcp")
        if not cfg:
            raise RevitError("revit-model-mcp is not configured in ~/.claude.json; set REVIT_MCP_COMMAND")
        command = cfg["command"]
        args = cfg.get("args", [])
        env.update(cfg.get("env", {}))
    return StdioServerParameters(command=command, args=args, env=env)


class RevitClient:
    def __init__(self):
        self._session: ClientSession | None = None
        self._ready = asyncio.Event()
        self._task: asyncio.Task | None = None
        self.error: str | None = None

    async def start(self):
        self._task = asyncio.create_task(self._run())

    async def stop(self):
        if self._task:
            self._task.cancel()

    @property
    def connected(self) -> bool:
        return self._session is not None

    async def _run(self):
        while True:
            try:
                async with stdio_client(_server_params()) as (r, w):
                    async with ClientSession(r, w) as s:
                        await s.initialize()
                        self._session, self.error = s, None
                        self._ready.set()
                        await asyncio.Event().wait()  # keep the session open
            except asyncio.CancelledError:
                raise
            except BaseException as e:  # noqa: BLE001 - reconnect on anything
                self.error = f"{type(e).__name__}: {e}"
                self._session = None
                self._ready.clear()
                await asyncio.sleep(5)

    @staticmethod
    def _parse(res) -> dict:
        sc = getattr(res, "structured_content", None)
        text = "\n".join(c.text for c in res.content if getattr(c, "type", "") == "text")
        if getattr(res, "is_error", False):
            raise RevitError(text or "Revit MCP tool error")
        if isinstance(sc, dict) and sc:
            return sc
        try:
            return json.loads(text)
        except (json.JSONDecodeError, TypeError):
            return {"text": text}

    @staticmethod
    def _find_token(d: dict) -> str | None:
        """A confirmation challenge carries a token; look for it in the usual places."""
        for scope in (d, d.get("data") if isinstance(d.get("data"), dict) else {}):
            for key in ("confirm_token", "confirmToken", "confirmationToken"):
                if isinstance(scope.get(key), str) and scope.get(key):
                    return scope[key]
        return None

    @staticmethod
    def _pending_job(d: dict) -> str | None:
        if d.get("data") == "waiting_approval" or d.get("state") == "waiting_approval" or d.get("status") == "running":
            return d.get("jobId")
        return None

    async def call(self, tool: str, args: dict | None = None, *, max_wait: float = 3600) -> dict:
        """Call a tool; if Revit queues it (approval prompt / long job), poll until done."""
        try:
            await asyncio.wait_for(self._ready.wait(), 30)
        except asyncio.TimeoutError:
            raise RevitError(f"Not connected to Revit MCP ({self.error or 'starting'})")
        args = dict(args or {})
        res = await self._session.call_tool(tool, args)
        d = self._parse(res)
        token = None if args.get("confirm_token") else self._find_token(d)
        if token:  # two-step handshake: the user already approved this exact action in the app
            args["confirm_token"] = token
            d = self._parse(await self._session.call_tool(tool, args))
        loop = asyncio.get_running_loop()
        end = loop.time() + max_wait
        while (job := self._pending_job(d)) and loop.time() < end:
            res = await self._session.call_tool("revit_jobs", {"job_id": job, "wait_seconds": 40})
            d = self._parse(res)
        if self._pending_job(d):
            raise RevitError(f"Revit job {self._pending_job(d)} still pending after {max_wait:.0f}s")
        if d.get("success") is False:
            raise RevitError(d.get("message") or d.get("error") or json.dumps(d)[:500])
        return d


revit = RevitClient()
