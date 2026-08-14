import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

type Credentials = { email: string; password: string };

function requiredCredentials(prefix: "USER" | "ADMIN"): Credentials {
  const email = process.env[`E2E_FIXTURE_${prefix}_EMAIL`];
  const password = process.env[`E2E_FIXTURE_${prefix}_PASSWORD`];
  if (!email || !password) {
    throw new Error(`Missing Phase 04D ${prefix.toLowerCase()} accessibility credentials`);
  }
  return { email, password };
}

async function login(page: Page, credentials: Credentials) {
  await page.goto("/login");
  await page.getByLabel("邮箱").fill(credentials.email);
  await page.getByLabel("密码").fill(credentials.password);
  await page.getByRole("button", { name: "登录" }).click();
  await expect(page).toHaveURL(/\/subscriptions$/);
}

async function expectAccessible(page: Page, path: string) {
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(path, { waitUntil: "networkidle" });
  await expect(page.locator("#main-content")).toHaveCount(1);
  await page.evaluate(async () => {
    const finite = document.getAnimations().filter((animation) => animation.effect?.getTiming().iterations !== Infinity);
    await Promise.all(finite.map((animation) => animation.finished.catch(() => undefined)));
  });
  const results = await new AxeBuilder({ page }).analyze();
  const blocking = results.violations.filter(
    (violation) => violation.impact === "serious" || violation.impact === "critical",
  );
  expect(blocking, `${path} serious/critical accessibility violations`).toEqual([]);
  expect(pageErrors, `${path} page errors`).toEqual([]);
}

async function expectSkipLink(page: Page, path: string) {
  await page.goto(path);
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "跳到主要内容" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeVisible();
  await expect(skip).toHaveAttribute("href", "#main-content");
  await expect(page.locator("#main-content")).toHaveCount(1);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#main-content$/);
}

test("@a11y public pages have no serious or critical violations", async ({ page }) => {
  for (const path of ["/", "/login", "/register", "/privacy", "/sources"]) {
    await expectAccessible(page, path);
  }
});

test("@a11y public skip link is keyboard reachable and targets every main landmark", async ({
  page,
}) => {
  for (const path of ["/", "/login", "/register", "/privacy", "/sources"]) {
    await expectSkipLink(page, path);
  }
});

test("@a11y authenticated reader pages remain accessible at desktop and 390px", async ({ page }) => {
  await login(page, requiredCredentials("USER"));
  for (const path of [
    "/subscriptions",
    "/feeds",
    "/subscriptions/preprints/new",
    "/corrections",
  ]) {
    await expectAccessible(page, path);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/subscriptions", "/feeds", "/subscriptions/preprints/new"]) {
    await expectAccessible(page, path);
    const overflows = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(overflows, `${path} horizontal overflow at 390px`).toBe(false);
  }
});

test("@a11y authenticated reader keyboard paths expose focus and no trap", async ({ page }) => {
  await login(page, requiredCredentials("USER"));
  await expectSkipLink(page, "/subscriptions");
  const visited = new Set<string>();
  for (let index = 0; index < 16; index += 1) {
    await page.keyboard.press("Tab");
    const active = await page.evaluate(() => {
      const element = document.activeElement as HTMLElement | null;
      if (!element) return "none";
      const style = window.getComputedStyle(element);
      return `${element.tagName}:${element.textContent?.trim().slice(0, 40) ?? ""}:${style.outlineStyle}:${style.outlineWidth}`;
    });
    visited.add(active);
  }
  expect(visited.size).toBeGreaterThan(4);
  expect([...visited].some((value) => !value.endsWith(":none:0px"))).toBe(true);
});

test("@a11y admin pages have no serious or critical violations", async ({ page }) => {
  await login(page, requiredCredentials("ADMIN"));
  for (const path of ["/admin/sources", "/admin/failures", "/admin/corrections"]) {
    await expectAccessible(page, path);
  }
});
