"""AMQP consumers for the AI worker."""

from app.consumers.inbound_consumer import InboundConsumer
from app.consumers.kb_consumer import KbIngestConsumer
from app.consumers.status_consumer import StatusConsumer

__all__ = ["InboundConsumer", "KbIngestConsumer", "StatusConsumer"]
