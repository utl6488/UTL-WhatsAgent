"""Agent-side handoff helpers (Phase 11).

* `AgentOutboundPublisher` — publishes agent replies to `whatsapp.outbound`.
* `PresenceStore` — thin wrapper over Redis for agent heartbeats. Symmetric with
  `services/ai-worker/app/handoff/presence.py::AgentPresence` (same Redis key).
"""

from app.handoff.outbound import AgentOutboundPublisher, InMemoryAgentOutbound
from app.handoff.presence_store import InMemoryPresenceStore, PresenceStore

__all__ = [
    "AgentOutboundPublisher",
    "InMemoryAgentOutbound",
    "InMemoryPresenceStore",
    "PresenceStore",
]
