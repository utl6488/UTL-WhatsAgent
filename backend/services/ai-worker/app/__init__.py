"""UTL-WhatsAgent AI worker.

Phase 6 scope: consume `whatsapp.inbound.ai` + `whatsapp.status`, persist rows, dedupe
on wamid, serialize per-conversation processing via Redis. LangGraph pipeline and LLM
calls arrive in Phase 8+.
"""
