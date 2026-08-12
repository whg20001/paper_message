import { expect, test, type Page, type Route } from "@playwright/test";

const admin = { id: "11111111-1111-4111-8111-111111111111", email: "admin@example.com", role: "admin", created_at: "2026-08-11T00:00:00Z" };
const reader = { ...admin, id: "22222222-2222-4222-8222-222222222222", email: "reader@example.com", role: "user" };
const watch = { id: 17, source: "crossref", watch_type: "journal", scope_label: "Journal of Verifiable Systems", enabled: true, state: "active", pause_reason_code: null, poll_interval_seconds: 3600, consecutive_errors: 0, last_error_code: null, last_attempt_at: "2026-08-11T00:00:00Z", last_success_at: "2026-08-11T00:00:00Z", next_run_at: "2026-08-11T01:00:00Z" };

async function installIdentity(page: Page, role: "user" | "admin") {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: role === "admin" ? admin : reader }));
  await page.route("**/api/v1/auth/csrf", (route) => route.fulfill({ json: { csrf_token: "phase04b-csrf" } }));
}

function mutation(route: Route, result: Record<string, unknown>, status = 200) {
  expect(route.request().headers()["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
  expect(route.request().headers()["x-csrf-token"]).toBe("phase04b-csrf");
  return route.fulfill({ status, json: result });
}

test("@phase04b public privacy and source boundaries are discoverable", async ({ page }) => {
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "只保存完成论文日报所需的数据。" })).toBeVisible();
  await expect(page.getByText(/不保存原始 IP/)).toBeVisible();
  await expect(page.getByText(/没有自动保留期限/)).toBeVisible();
  await page.goto("/sources");
  await expect(page.getByRole("heading", { name: "平台协作在后台，来源证据留在每条记录上。" })).toBeVisible();
  await expect(page.getByText(/持续 live 开关保持关闭/)).toBeVisible();
  await expect(page.getByText("Thank you to arXiv for use of its open access interoperability.")).toBeVisible();
});

test("@phase04b non-admin guard does not call protected list endpoint", async ({ page }) => {
  await installIdentity(page, "user");
  let protectedCalls = 0;
  await page.route("**/api/v1/admin/**", (route) => {
    protectedCalls += 1;
    return route.fulfill({ status: 404, json: { error: { message: "Not found" } } });
  });
  await page.goto("/admin/sources");
  await expect(page).toHaveURL(/\/not-found$/);
  expect(protectedCalls).toBe(0);
});

test("@phase04b admin source pause and resume show audit references", async ({ page }) => {
  await installIdentity(page, "admin");
  let paused = false;
  await page.route("**/api/v1/admin/source-watches", (route) => route.fulfill({ json: { total: 1, limit: 50, offset: 0, items: [{ ...watch, state: paused ? "manual_paused" : "active", pause_reason_code: paused ? "admin_manual" : null }] } }));
  await page.route("**/api/v1/admin/source-watches/17/pause", (route) => {
    paused = true;
    return mutation(route, { status: "paused", audit_event_id: 901, recovery_request_id: null, blocked_reason: null });
  });
  await page.route("**/api/v1/admin/source-watches/17/resume", (route) => {
    paused = false;
    return mutation(route, { status: "resumed", audit_event_id: 902, recovery_request_id: null, blocked_reason: null });
  });
  await page.goto("/admin/sources");
  await expect(page.getByText("Journal of Verifiable Systems")).toBeVisible();
  await page.getByRole("button", { name: "人工暂停" }).click();
  await expect(page.getByText(/audit #901/)).toBeVisible();
  await page.getByRole("button", { name: "恢复" }).click();
  await expect(page.getByText(/audit #902/)).toBeVisible();
});

test("@phase04b failure UI distinguishes record rejection and source recovery", async ({ page }) => {
  await installIdentity(page, "admin");
  await page.route("**/api/v1/admin/failures", (route) => route.fulfill({ json: { total: 2, limit: 50, offset: 0, items: [
    { id: 1, kind: "record_rejection", source: "crossref", error_code: "normalization_failed", status: "open", retryable: false, attempt_count: 1, occurred_at: "2026-08-11T00:00:00Z", source_watch_id: 17, recovery_request_id: null, recovery_status: null },
    { id: 2, kind: "source_run", source: "openalex", error_code: "openalex_retryable", status: "open", retryable: true, attempt_count: 5, occurred_at: "2026-08-11T00:00:00Z", source_watch_id: 18, recovery_request_id: null, recovery_status: null },
  ] } }));
  await page.route("**/api/v1/admin/source-run-failures/2/retry", (route) => mutation(route, { status: "retry_accepted", audit_event_id: 903, recovery_request_id: "33333333-3333-4333-8333-333333333333", blocked_reason: null }, 202));
  await page.goto("/admin/failures");
  await expect(page.getByText("不可通用重试")).toBeVisible();
  await page.getByRole("button", { name: "请求恢复窗口" }).click();
  await expect(page.getByText(/audit #903/)).toBeVisible();
});

test("@phase04b correction payload remains inert text in user and admin UI", async ({ page }) => {
  const item = { id: "44444444-4444-4444-8444-444444444444", user_id: reader.id, user_label: "reader", paper_id: 81, paper_title: "Safe title", field_name: "title", claimed_value: "<img src=x onerror=alert(1)>", reason: "<script>alert(1)</script> remains inert", status: "pending", resolution_note: null, resolved_at: null, created_at: "2026-08-11T00:00:00Z", updated_at: "2026-08-11T00:00:00Z" };
  await installIdentity(page, "user");
  await page.route("**/api/v1/corrections", (route) => route.fulfill({ json: { total: 1, limit: 20, offset: 0, items: [item] } }));
  await page.goto("/corrections?paper_id=81");
  await expect(page.getByLabel("内部论文编号")).toHaveValue("81");
  await expect(page.getByText(/<img src=x onerror=alert\(1\)>/)).toBeVisible();
  await expect(page.locator("img[src='x']")).toHaveCount(0);
  await expect(page.locator("script").filter({ hasText: "alert(1)" })).toHaveCount(0);

  await page.unrouteAll({ behavior: "wait" });
  await installIdentity(page, "admin");
  await page.route("**/api/v1/admin/corrections", (route) => route.fulfill({ json: { total: 1, limit: 50, offset: 0, items: [item] } }));
  await page.route("**/api/v1/admin/corrections/44444444-4444-4444-8444-444444444444/resolve", (route) => mutation(route, { status: "correction_rejected", audit_event_id: 904, recovery_request_id: null, blocked_reason: null }));
  await page.goto("/admin/corrections");
  await expect(page.getByText(/<img src=x onerror=alert\(1\)>/)).toBeVisible();
  await expect(page.locator("img[src='x']")).toHaveCount(0);
  page.once("dialog", (dialog) => dialog.accept("来源记录不支持该变更。"));
  await page.getByRole("button", { name: "拒绝请求" }).click();
  await expect(page.getByText(/audit #904/)).toBeVisible();
});
