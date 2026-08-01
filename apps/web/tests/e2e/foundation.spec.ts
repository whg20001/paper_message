import { expect, test } from "@playwright/test";

test("@foundation shows a ready platform", async ({ page, request }) => {
  const liveResponse = await request.get("/health/live");
  const readyResponse = await request.get("/health/ready");

  expect(liveResponse.ok()).toBeTruthy();
  expect(await liveResponse.json()).toEqual({ status: "live" });
  expect(readyResponse.ok()).toBeTruthy();

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "按期刊，读真正相关的论文。" })).toBeVisible();
  await expect(page.getByText("Paper Daily API 0.1.0")).toBeVisible();
  await expect(page.getByText("PostgreSQL", { exact: true })).toBeVisible();
  await expect(page.getByText("Redis", { exact: true })).toBeVisible();
});
