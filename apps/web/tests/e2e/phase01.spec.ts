import { expect, test } from "@playwright/test";

test("@crossref register, login, protect dashboard and logout", async ({ page }) => {
  const email = `phase01-${Date.now()}@example.com`;
  const password = "A sufficiently long browser phrase 42!";

  await page.goto("/register");
  await page.getByLabel("邮箱").fill(email);
  await page.getByLabel("密码").fill(password);
  await page.getByRole("button", { name: "创建账户" }).click();
  await expect(page.getByText("账户已处理，请登录继续。")).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("邮箱").fill(email);
  await page.getByLabel("密码").fill(password);
  await page.getByRole("button", { name: "登录" }).click();
  await expect(page).toHaveURL(/\/subscriptions$/);
  await expect(page.getByRole("heading", { name: "期刊与预印本关注列表" })).toBeVisible();
  await expect(page.getByText(email)).toBeVisible();
  await expect(page.getByText("从期刊或研究分类开始")).toBeVisible();
  const introActions = page.locator(".intro-action-links");
  const journalAction = introActions.getByRole("link", { name: "新建期刊订阅" });
  const preprintAction = introActions.getByRole("link", { name: "发现预印本" });
  const [journalBox, preprintBox] = await Promise.all([
    journalAction.boundingBox(),
    preprintAction.boundingBox(),
  ]);
  expect(journalBox).not.toBeNull();
  expect(preprintBox).not.toBeNull();
  expect(Math.abs(journalBox!.width - preprintBox!.width)).toBeLessThanOrEqual(1);

  await page.reload();
  await expect(page.getByRole("heading", { name: "期刊与预印本关注列表" })).toBeVisible();
  await page.getByRole("button", { name: "退出" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.goto("/subscriptions");
  await expect(page).toHaveURL(/\/login$/);
});
