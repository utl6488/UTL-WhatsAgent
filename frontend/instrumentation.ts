import { initSentry } from "@/lib/observability/sentry";

export function register() {
  initSentry();
}
