import { expect, test } from "@playwright/test";

const paper = {
  id: 42,
  record_kind: "unknown",
  doi: null,
  arxiv_id: null,
  current_revision: null,
  first_submitted_at: null,
  latest_revision_at: null,
  title: "Machine learning for open research",
  container_title: null,
  work_type: "article",
  issued_date: null,
  published_date: "2026-08-01",
  published_online_date: null,
  published_print_date: null,
  volume: null,
  issue: null,
  pages: null,
  article_number: null,
  official_url: "https://openalex.org/W123456",
  authors: [{ order: 0, display_name: "Ada Lovelace", orcid: null, affiliation: "Public University", source_platform: "openalex" }],
  subjects: [],
  keywords: [{ value: "Machine Learning", keyword_type: "openalex_keyword", source_platform: "openalex" }],
  topics: [{ topic_id: 7, topic_name: "Machine Learning", topic_source_id: "T1", subfield_name: "Artificial Intelligence", field_name: "Computer Science", domain_name: "Physical Sciences", score: 0.91, source_platform: "openalex" }],
  categories: [],
  relations: [],
  sources: [{ platform: "openalex", source_record_id: "W123456", source_url: "https://openalex.org/W123456", source_status: "active", source_created_at: "2026-08-01T00:00:00Z", source_updated_at: "2026-08-01T01:00:00Z", retrieved_at: "2026-08-01T02:00:00Z" }],
  last_verified_at: "2026-08-01T02:00:00Z",
};

const subscription = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "Open research ML",
  enabled: true,
  subscription_type: "journal",
  source_platforms: ["crossref", "openalex"],
  journal_id: 5,
  journal_name: "Journal of Open Source Software",
  canonical_issn: "2475-9066",
  issns: ["2475-9066"],
  source_watch_ids: [11, 12],
  filters: [{ filter_type: "include_keyword", value: "machine learning" }, { filter_type: "exclude_keyword", value: "editorial" }],
  taxonomy_nodes: [{ id: 7, node_type: "topic", source_platform: "openalex", source_id: "T1", display_name: "Machine Learning" }],
  timezone: "UTC",
  daily_item_limit: 20,
  filter_version: 1,
  configuration_status: "ready",
  created_at: "2026-08-01T00:00:00Z",
  updated_at: "2026-08-01T00:00:00Z",
};

test("@matching journal-first cold preview shows matched-only results and saves", async ({ page }) => {
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({ json: { csrf_token: "fixture-csrf-token" } });
  });
  await page.route("**/api/v1/catalog/journals?*", async (route) => {
    await route.fulfill({ json: { items: [{ title: "Journal of Open Source Software", publisher: "Open Journals", canonical_issn: "2475-9066", issns: [{ issn: "2475-9066", media_type: "electronic" }] }] } });
  });
  await page.route("**/api/v1/catalog/topics?*", async (route) => {
    await route.fulfill({ json: { items: [{ domain: { id: 4, node_type: "domain", source_id: "domains/3", display_name: "Physical Sciences" }, field: { id: 5, node_type: "field", source_id: "fields/17", display_name: "Computer Science" }, subfield: { id: 6, node_type: "subfield", source_id: "subfields/1702", display_name: "Artificial Intelligence" }, topic: { id: 7, node_type: "topic", source_id: "T1", display_name: "Machine Learning" }, path_label: "Physical Sciences · Computer Science · Artificial Intelligence · Machine Learning" }] } });
  });

  let previewCalls = 0;
  await page.route("**/api/v1/subscriptions/preview", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.source_platform).toBeUndefined();
    expect(body.taxonomy_node_ids).toEqual([7]);
    previewCalls += 1;
    const ready = previewCalls > 1;
    await route.fulfill({ json: { journal_id: 5, journal_name: "Journal of Open Source Software", canonical_issn: "2475-9066", issns: ["2475-9066"], sync_state: ready ? "ready" : "partial", source_states: [{ platform: "crossref", state: "ready", last_success_at: "2026-08-01T00:00:00Z", code: null }, { platform: "openalex", state: ready ? "ready" : "syncing", last_success_at: ready ? "2026-08-01T00:00:00Z" : null, code: null }], retry_after_seconds: ready ? null : 3, is_complete: ready, candidate_count: 17, match_count: 1, items: [{ paper, score: 11, reasons: [{ rule: "title_phrase", value: "machine learning", score: 5 }, { rule: "source_keyword", value: "machine learning", score: 3 }, { rule: "taxonomy", taxonomy_node_id: 7, score: 3 }] }] } });
  });
  await page.route("**/api/v1/subscriptions", async (route) => {
    if (route.request().method() === "POST") await route.fulfill({ status: 201, json: subscription });
    else await route.fallback();
  });
  await page.route(`**/api/v1/subscriptions/${subscription.id}`, async (route) => { await route.fulfill({ json: subscription }); });
  await page.route(`**/api/v1/subscriptions/${subscription.id}/records?*`, async (route) => { await route.fulfill({ json: { items: [paper], label: "当前期刊记录", materialized: false, limit: 20, offset: 0, total: 1 } }); });

  await page.goto("/subscriptions/new");
  await page.getByLabel("期刊名称或 ISSN").fill("Journal of Open Source Software");
  await page.getByRole("button", { name: "检索期刊" }).click();
  await page.getByRole("button", { name: /Journal of Open Source Software/ }).click();
  await page.getByLabel("研究领域或主题").fill("machine learning");
  await page.getByRole("button", { name: "查找领域" }).click();
  await page.getByRole("button", { name: /Machine Learning.*Physical Sciences/ }).click();
  await page.getByRole("textbox", { name: "包含标签" }).fill("machine learning");
  await page.getByRole("textbox", { name: "包含标签" }).press("Enter");
  await page.getByRole("textbox", { name: "排除标签" }).fill("editorial");
  await page.getByRole("textbox", { name: "排除标签" }).press("Enter");
  await page.getByRole("button", { name: "预览匹配论文" }).click();

  await expect(page.getByText("已有部分结果")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Machine learning for open research" })).toBeVisible();
  await expect(page.getByText("17 篇候选中匹配 1 篇")).toBeVisible();
  await expect(page.getByText("machine learning +5")).toBeVisible();
  await expect(page.getByText("缓存已就绪")).toBeVisible({ timeout: 7000 });
  expect(previewCalls).toBeGreaterThan(1);
  await page.screenshot({
    fullPage: true,
    path: "../../process/features/paper-daily-mvp/reports/harness/phase-02/subscription-preview-desktop.png",
  });

  await page.getByRole("button", { name: "保存订阅" }).click();
  await expect(page).toHaveURL(new RegExp(`/subscriptions/${subscription.id}$`));
  await expect(page.getByRole("heading", { name: "Open research ML" })).toBeVisible();
  await expect(page.getByText("已配置领域")).toBeVisible();
});
