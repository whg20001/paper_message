import { expect, test } from "@playwright/test";

const paper = {
  id: 42, record_kind: "unknown", doi: null, arxiv_id: null, current_revision: null, first_submitted_at: null, latest_revision_at: null, title: "Machine learning for open research", container_title: null, work_type: "article", issued_date: null, published_date: "2026-08-01", published_online_date: null, published_print_date: null, volume: null, issue: null, pages: null, article_number: null, official_url: "https://openalex.org/W123456",
  authors: [{ order: 0, display_name: "Ada Lovelace", orcid: null, affiliation: "Public University", source_platform: "openalex" }], subjects: [],
  keywords: [{ value: "Machine Learning", keyword_type: "openalex_keyword", source_platform: "openalex" }],
  topics: [{ topic_id: 7, topic_name: "Machine Learning", topic_source_id: "T1", subfield_name: "Artificial Intelligence", field_name: "Computer Science", domain_name: "Physical Sciences", score: 0.91, source_platform: "openalex" }], categories: [], relations: [],
  sources: [{ platform: "openalex", source_record_id: "W123456", source_url: "https://openalex.org/W123456", source_status: "active", source_created_at: "2026-08-01T00:00:00Z", source_updated_at: "2026-08-01T01:00:00Z", retrieved_at: "2026-08-01T02:00:00Z" }], last_verified_at: "2026-08-01T02:00:00Z",
};

const subscription = {
  id: "11111111-1111-4111-8111-111111111111", name: "Open research ML", enabled: true, subscription_type: "journal", source_platforms: ["crossref", "openalex"], journal_id: 5, journal_name: "Journal of Open Source Software", canonical_issn: "2475-9066", issns: ["2475-9066"], source_watch_ids: [11, 12], filters: [{ filter_type: "include_keyword", value: "machine learning" }], taxonomy_nodes: [{ id: 7, node_type: "topic", source_platform: "openalex", source_id: "T1", display_name: "Machine Learning" }], timezone: "UTC", daily_item_limit: 20, filter_version: 1, configuration_status: "ready", created_at: "2026-08-01T00:00:00Z", updated_at: "2026-08-01T00:00:00Z",
};

const feedItem = { paper, selected_revision: null, matches: [{ subscription_id: subscription.id, subscription_name: subscription.name, score: 11, reasons: [{ rule: "title_phrase", value: "machine learning", score: 5 }, { rule: "taxonomy", taxonomy_node_id: 7, score: 3 }] }] };

test("@feeds materialized latest/history feed supports provenance, no DOI and mobile layout", async ({ page }) => {
  await page.route("**/api/v1/subscriptions", async (route) => {
    if (route.request().method() === "GET") await route.fulfill({ json: { items: [subscription] } });
    else await route.fallback();
  });
  let latestCalls = 0;
  await page.route("**/api/v1/feeds/latest?*", async (route) => {
    latestCalls += 1;
    await route.fulfill({ status: latestCalls === 1 ? 202 : 200, json: { status: latestCalls === 1 ? "partial" : "ready", feed_dates: ["2026-08-01"], retry_after_seconds: latestCalls === 1 ? 3 : null, items: [feedItem] } });
  });
  await page.route("**/api/v1/feeds/2026-08-01?*", async (route) => {
    await route.fulfill({ json: { status: "ready", feed_dates: ["2026-08-01"], retry_after_seconds: null, items: [feedItem] } });
  });
  await page.route("**/api/v1/papers/42", async (route) => { await route.fulfill({ json: paper }); });

  await page.goto(`/feeds?subscription_id=${subscription.id}`);
  await expect(page.getByRole("heading", { name: "Open research ML" })).toBeVisible();
  await expect(page.getByText("部分日报已就绪")).toBeVisible();
  await expect(page.getByRole("heading", { name: paper.title })).toBeVisible();
  await expect(page.getByText("来自订阅")).toBeVisible();
  await expect(page.getByText("日报已就绪", { exact: true })).toBeVisible({ timeout: 7000 });
  expect(latestCalls).toBeGreaterThan(1);
  await page.screenshot({
    fullPage: true,
    path: "../../process/features/paper-daily-mvp/reports/harness/phase-02/daily-feed-desktop.png",
  });

  await page.getByRole("link", { name: paper.title }).click();
  await expect(page).toHaveURL(/\/papers\/42$/);
  await expect(page.getByText("未分配 DOI")).toBeVisible();
  await expect(page.getByRole("link", { name: "打开 OpenAlex 记录 ↗" })).toHaveAttribute("href", "https://openalex.org/W123456");

  await page.goto(`/feeds?subscription_id=${subscription.id}`);
  await page.getByLabel("历史日期").fill("2026-08-01");
  await page.getByRole("button", { name: "打开快照" }).click();
  await expect(page).toHaveURL(new RegExp(`/feeds/2026-08-01\\?subscription_id=${subscription.id}`));
  await expect(page.getByRole("heading", { name: "Open research ML" })).toBeVisible();
  await expect(page.getByText("历史日报")).not.toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { name: "Open research ML" })).toBeVisible();
  const overflows = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflows).toBe(false);
  await page.screenshot({
    fullPage: true,
    path: "../../process/features/paper-daily-mvp/reports/harness/phase-02/daily-feed-mobile.png",
  });
});

test("@feeds inaccessible subscription does not leak a feed", async ({ page }) => {
  await page.route("**/api/v1/subscriptions", async (route) => { await route.fulfill({ json: { items: [] } }); });
  await page.route("**/api/v1/feeds/latest?*", async (route) => { await route.fulfill({ status: 404, json: { detail: "Subscription not found" } }); });
  await page.goto("/feeds?subscription_id=22222222-2222-4222-8222-222222222222");
  await expect(page.getByText("日报不可用")).toBeVisible();
  await expect(page.getByText("Subscription not found")).toBeVisible();
  await expect(page.getByText(paper.title)).not.toBeVisible();
});
