"""Human handoff plumbing (Phase 11).

* `AgentPresence` — Redis sorted-set of currently-online agents per tenant.
* `RoundRobinAssigner` — least-recently-assigned selection strategy.
"""

from app.handoff.assigner import NoAgentAvailableError, RoundRobinAssigner
from app.handoff.presence import AgentPresence

__all__ = ["AgentPresence", "NoAgentAvailableError", "RoundRobinAssigner"]
