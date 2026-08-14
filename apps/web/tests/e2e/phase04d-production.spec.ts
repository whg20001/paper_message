import { expect, test, type Page } from "@playwright/test";

type Credentials = { email: string; password: string };

function credentials(prefix: "USER" | "ADMIN"): Credentials {
  const email = process.env[`E2E_FIXTURE_${prefix}_EMAIL`];
  const password = process.env[`E2E_FIXTURE_${prefix}_PASSWORD`];
  if (!email || !password) throw new Error(`Missing Phase 04D ${prefix.toLowerCase()} credentials`);
  return { email, password };
}

async function login(page: Page, value: Credentials) {
  await page.goto("/login");
  await page.getByLabel("邮箱").fill(value.email);
  await page.getByLabel("密码").fill(value.password);
  await page.getByRole("button", { name: "登录" }).click();
  await expect(page).toHaveURL(/\/subscriptions$/);
}

function expectUuid(value: string | undefined) {
  expect(value).toMatch(
    /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
  );
}

test("@phase04d production HTTPS headers request IDs and CSP remain usable", async ({
  page,
  request,
}) => {
  const pageErrors: string[] = [];
  const cspErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && /content security policy|refused to/i.test(message.text())) {
      cspErrors.push(message.text());
    }
  });

  const attackerId = "attacker@example.test";
  const response = await request.get("/health/live", { headers: { "x-request-id": attackerId } });
  expect(response.ok()).toBeTruthy();
  expectUuid(response.headers()["x-request-id"]);
  expect(response.headers()["x-request-id"]).not.toBe(attackerId);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "按期刊，读真正相关的论文。" })).toBeVisible();
  const headers = await page.request.get("/");
  expect(headers.headers()["strict-transport-security"]).toBe("max-age=31536000");
  expect(headers.headers()["x-content-type-options"]).toBe("nosniff");
  expect(headers.headers()["x-frame-options"]).toBe("DENY");
  expect(headers.headers()["permissions-policy"]).toContain("camera=()");
  const csp = headers.headers()["content-security-policy"] ?? "";
  expect(csp).toContain("default-src 'self'");
  expect(csp).toContain("object-src 'none'");
  expect(csp).not.toContain("unsafe-eval");
  expect(csp).not.toContain("*");
  expect(pageErrors).toEqual([]);
  expect(cspErrors).toEqual([]);
  await page.screenshot({
    path: "../../process/features/paper-daily-mvp/reports/harness/phase-04d/production-home-desktop.png",
    fullPage: true,
  });
});

test("@phase04d production reader cookie and seeded feed are usable", async ({ page, request }) => {
  expect((await request.get("/metrics")).status()).toBe(404);
  await login(page, credentials("USER"));

  const cookies = await page.context().cookies();
  const session = cookies.find((cookie) => cookie.name === "__Host-paper_daily_session");
  expect(session).toBeDefined();
  expect(session?.secure).toBe(true);
  expect(session?.httpOnly).toBe(true);
  expect(session?.sameSite).toBe("Lax");
  expect(session?.path).toBe("/");
  expect(session?.domain).toBe("paper-daily.localhost");

  await page.goto("/feeds");
  await expect(page.getByRole("heading", { name: "Phase 04D resilient research systems" })).toBeVisible();
  await page.screenshot({
    path: "../../process/features/paper-daily-mvp/reports/harness/phase-04d/production-feed-desktop.png",
    fullPage: true,
  });
});

test("@phase04d production admin surfaces load from seeded fixture state", async ({ page }) => {
  await login(page, credentials("ADMIN"));
  await page.goto("/admin/sources");
  await expect(page.getByRole("heading", { name: "来源运行状态" })).toBeVisible();
  await page.goto("/admin/corrections");
  await expect(page.getByRole("heading", { name: "纠错审核" })).toBeVisible();
  await page.screenshot({
    path: "../../process/features/paper-daily-mvp/reports/harness/phase-04d/production-admin-desktop.png",
    fullPage: true,
  });
});

test("@phase04d 390px production layout has no horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "只保存完成论文日报所需的数据。" })).toBeVisible();
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflows).toBe(false);
  await page.screenshot({
    path: "../../process/features/paper-daily-mvp/reports/harness/phase-04d/production-privacy-mobile.png",
    fullPage: true,
  });
});
