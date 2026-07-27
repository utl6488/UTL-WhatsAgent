"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { NotificationPreferencesResponse, NotificationPreference } from "../types";

/**
 * Fetch notification preferences.
 */
export function useNotificationPreferences() {
  return useQuery({
    queryKey: qk.notifications.preferences(),
    queryFn: async () => {
      const data = (await endpoints.notifications.preferences()) as NotificationPreferencesResponse;
      return data;
    },
  });
}

/**
 * Update notification preferences (pessimistic — waits for server confirmation).
 */
export function useUpdateNotificationPreferences() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (preferences: NotificationPreference[]) => {
      return endpoints.notifications.updatePreferences({ preferences });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: qk.notifications.preferences() });
    },
  });
}
