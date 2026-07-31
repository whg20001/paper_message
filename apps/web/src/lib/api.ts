import { createApiClient } from "@paper-daily/api-client";

export function apiClient() {
  const baseUrl = typeof window === "undefined" ? "" : window.location.origin;
  return createApiClient(baseUrl);
}

export async function fetchCsrfToken(): Promise<string> {
  const result = await apiClient().GET("/api/v1/auth/csrf", { cache: "no-store" });
  if (!result.data) {
    throw new Error(publicApiError(result.error, "无法建立安全会话，请重试。"));
  }
  return result.data.csrf_token;
}

export function publicApiError(error: unknown, fallback: string): string {
  if (typeof error !== "object" || error === null) {
    return fallback;
  }
  const candidate = error as { error?: { message?: unknown }; detail?: unknown };
  if (typeof candidate.error?.message === "string") {
    return candidate.error.message;
  }
  if (typeof candidate.detail === "string") {
    return candidate.detail;
  }
  return fallback;
}
