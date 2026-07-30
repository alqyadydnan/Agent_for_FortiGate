"""
FortiGuardianAgent: the natural-language interface over the MCP tools.

Flow for a question like "ماذا حدث اليوم؟" / "What happened today?":

  1. The question + tool schemas are sent to the configured LLM
     (Anthropic Claude API, or a local Ollama model).
  2. The LLM decides which tool(s) to call (e.g. get_today_summary,
     detect_intrusions) and with what arguments.
  3. The agent executes those tools against the local DB / FortiGate
     client (same functions the MCP server exposes) and feeds the
     results back to the LLM.
  4. The LLM produces a final natural-language answer, which is logged
     to `AgentQueryLog` for auditability.

Two backends are supported out of the box:
  * "claude"  -> Anthropic Messages API with native tool_use blocks.
  * "ollama"  -> local model via Ollama's OpenAI-compatible /api/chat,
                 using a lightweight ReAct-style prompt since not all
                 local models support structured tool calling.
"""
from __future__ import annotations

import json
import time
from typing import Any

import httpx
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tools import TOOL_REGISTRY, TOOL_SCHEMAS
from app.core.config import get_settings
from app.db.models import AgentQueryLog

settings = get_settings()

SYSTEM_PROMPT = (
    "You are FortiGuardian, an AI operations assistant for a FortiGate next-generation "
    "firewall. Answer the operator's question using the available tools to fetch real "
    "data -- never invent numbers. Be concise, precise, and flag anything security-relevant "
    "clearly. Reply in the same language the operator used (Arabic or English)."
)


class FortiGuardianAgent:
    def __init__(self, provider: str | None = None):
        self.provider = provider or settings.AI_PROVIDER

    async def ask(self, question: str, session: AsyncSession) -> dict[str, Any]:
        start = time.time()
        if self.provider == "claude" and settings.ANTHROPIC_API_KEY:
            answer, tools_used = await self._ask_claude(question, session)
        else:
            answer, tools_used = await self._ask_ollama(question, session)

        latency_ms = int((time.time() - start) * 1000)
        log = AgentQueryLog(
            question=question, answer=answer,
            tools_used=",".join(tools_used), latency_ms=latency_ms,
        )
        session.add(log)
        await session.commit()

        return {"answer": answer, "tools_used": tools_used, "latency_ms": latency_ms}

    # ------------------------------------------------------------------
    # Claude API backend (native tool_use)
    # ------------------------------------------------------------------
    async def _ask_claude(self, question: str, session: AsyncSession) -> tuple[str, list[str]]:
        tools_used: list[str] = []
        messages = [{"role": "user", "content": question}]

        async with httpx.AsyncClient(timeout=30) as client:
            for _ in range(5):  # bounded tool-use loop
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": settings.ANTHROPIC_API_KEY,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": settings.ANTHROPIC_MODEL,
                        "max_tokens": 1024,
                        "system": SYSTEM_PROMPT,
                        "messages": messages,
                        "tools": TOOL_SCHEMAS,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                content_blocks = data.get("content", [])
                messages.append({"role": "assistant", "content": content_blocks})

                tool_uses = [b for b in content_blocks if b.get("type") == "tool_use"]
                if not tool_uses:
                    text = "".join(b.get("text", "") for b in content_blocks if b.get("type") == "text")
                    return text, tools_used

                tool_results = []
                for call in tool_uses:
                    tools_used.append(call["name"])
                    result = await self._execute_tool(call["name"], call.get("input", {}), session)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": call["id"],
                        "content": json.dumps(result, default=str, ensure_ascii=False),
                    })
                messages.append({"role": "user", "content": tool_results})

        return "تعذر الحصول على إجابة كاملة ضمن عدد المحاولات المسموح.", tools_used

    # ------------------------------------------------------------------
    # Local Ollama backend (simple ReAct-style single-pass tool routing)
    # ------------------------------------------------------------------
    async def _ask_ollama(self, question: str, session: AsyncSession) -> tuple[str, list[str]]:
        tool_list = "\n".join(f"- {t['name']}: {t['description']}" for t in TOOL_SCHEMAS)
        routing_prompt = (
            f"{SYSTEM_PROMPT}\n\nAvailable tools:\n{tool_list}\n\n"
            f"Operator question: {question}\n\n"
            "Reply with ONLY a JSON object choosing the single best tool: "
            '{"tool": "<name>", "arguments": {}}'
        )
        tools_used: list[str] = []
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{settings.OLLAMA_BASE_URL}/api/generate",
                    json={"model": settings.OLLAMA_MODEL, "prompt": routing_prompt, "stream": False},
                )
                resp.raise_for_status()
                raw = resp.json().get("response", "{}")
                choice = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
                tool_name = choice.get("tool")
                args = choice.get("arguments", {})
        except Exception as exc:
            logger.warning(f"Ollama routing failed ({exc}); defaulting to get_today_summary")
            tool_name, args = "get_today_summary", {}

        if tool_name not in TOOL_REGISTRY:
            tool_name, args = "get_today_summary", {}

        tools_used.append(tool_name)
        result = await self._execute_tool(tool_name, args, session)

        summarize_prompt = (
            f"{SYSTEM_PROMPT}\n\nOperator question: {question}\n\n"
            f"Tool `{tool_name}` returned:\n{json.dumps(result, default=str, ensure_ascii=False)}\n\n"
            "Write a concise natural-language answer for the operator based only on this data."
        )
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{settings.OLLAMA_BASE_URL}/api/generate",
                    json={"model": settings.OLLAMA_MODEL, "prompt": summarize_prompt, "stream": False},
                )
                resp.raise_for_status()
                answer = resp.json().get("response", "").strip()
        except Exception as exc:
            logger.warning(f"Ollama summarization failed ({exc}); returning raw tool data")
            answer = json.dumps(result, default=str, ensure_ascii=False)

        return answer, tools_used

    @staticmethod
    async def _execute_tool(name: str, args: dict, session: AsyncSession) -> Any:
        fn = TOOL_REGISTRY.get(name)
        if not fn:
            return {"error": f"unknown tool {name}"}
        try:
            return await fn(session, **args)
        except Exception as exc:
            logger.error(f"Tool {name} failed: {exc}")
            return {"error": str(exc)}
