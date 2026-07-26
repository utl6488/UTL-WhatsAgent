"""LangGraph nodes. Each is `async def node(ctx: PipelineContext, ...) -> PipelineContext`."""

from app.graph.nodes.persist_inbound import persist_inbound

__all__ = ["persist_inbound"]
