import posthog from "posthog-js";

export function initPostHog() {
  const key = process.env.NEXT_PUBLIC_POSTHOG_KEY;
  if (!key || typeof window === "undefined") return;

  posthog.init(key, {
    api_host: "https://app.posthog.com",
    loaded: (ph) => {
      if (process.env.NEXT_PUBLIC_ENV === "development") {
        ph.opt_out_capturing();
      }
    },
  });
}

export { posthog };
