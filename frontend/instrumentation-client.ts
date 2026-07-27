import { initSentry } from "@/lib/observability/sentry";
import { initPostHog } from "@/lib/observability/posthog";

// Initialize Sentry for client-side error tracking
try {
  initSentry();
} catch (e) {
  console.warn("[observability] Sentry client init failed:", e);
}

// Initialize PostHog for product analytics
try {
  initPostHog();
} catch (e) {
  console.warn("[observability] PostHog init failed:", e);
}
