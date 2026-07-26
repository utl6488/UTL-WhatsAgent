// Canonical exchange / queue names.
//
// Mirrors PLAN §8. Import these constants; never hard-code the strings.

export const WHATSAPP_INBOUND_EXCHANGE = "whatsapp.inbound";
export const WHATSAPP_OUTBOUND_EXCHANGE = "whatsapp.outbound";

export const WHATSAPP_INBOUND_AI_QUEUE = "whatsapp.inbound.ai";
export const WHATSAPP_STATUS_QUEUE = "whatsapp.status";
export const WHATSAPP_OUTBOUND_QUEUE = "whatsapp.outbound";

/** Routing key for a normalized inbound message. */
export function inboundMessageRoutingKey(companyId: string, messageType: string): string {
  return `message.${companyId}.${messageType}`;
}

/** Routing key for a status callback (sent / delivered / read / failed). */
export function inboundStatusRoutingKey(companyId: string): string {
  return `status.${companyId}`;
}

/** Routing key for an outbound send command bound to a tenant. */
export function outboundSendRoutingKey(companyId: string): string {
  return `send.${companyId}`;
}

/** AMQP message headers we set on every publish. Keep in sync with the Python side. */
export interface CanonicalHeaders {
  company_id: string;
  schema_version: string;
  tenant_plan?: string;
  source?: string;
}
