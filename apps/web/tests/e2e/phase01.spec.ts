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
  await expect(page.getByRole("heading", { name: "你的期刊观察列表" })).toBeVisible();
  await expect(page.getByText(email)).toBeVisible();
  await expect(page.getByText("从一本期刊开始")).toBeVisible();

  await page.reload();
  await expect(page.getByRole("heading", { name: "你的期刊观察列表" })).toBeVisible();
  await page.getByRole("button", { name: "退出" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.goto("/subscriptions");
  await expect(page).toHaveURL(/\/login$/);
});
