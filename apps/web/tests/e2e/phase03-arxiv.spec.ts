import { expect, test, type Page } from "@playwright/test";

const relation = {
  direction: "outbound", relation_type: "published_as", status: "confirmed", confidence: 1,
  evidence: { method: "arxiv_doi", doi: "10.1000/example", exact_title: null, author_match: null, year_delta: null },
  related_paper: { id: 82, title: "Formal publication", record_kind: "journal_article", doi: "10.1000/example", arxiv_id: null, official_url: "https://doi.org/10.1000/example" },
};

const preprint = {
  id: 81, record_kind: "preprint", doi: null, arxiv_id: "1501.00001",
  current_revision: { id: 2, version_number: 2, version_label: "v2", submitted_at: "2015-01-02T00:00:00Z" },
  first_submitted_at: "2015-01-01T00:00:00Z", latest_revision_at: "2015-01-02T00:00:00Z",
  title: "Motor imagery brain-computer interface decoding", container_title: null, work_type: "preprint", issued_date: "2015-01-01",
  published_date: null, published_online_date: null, published_print_date: null, volume: null, issue: null, pages: null, article_number: null,
  official_url: "https://arxiv.org/abs/1501.00001",
  authors: [{ order: 0, display_name: "Ada Lovelace", orcid: null, affiliation: null, source_platform: "arxiv" }], subjects: [], keywords: [], topics: [],
  categories: [{ taxonomy_node_id: 31, code: "cs.HC", display_name: "Human-Computer Interaction", group_name: "Computer Science", archive_code: null, path_label: "Computer Science · Human-Computer Interaction", source_platform: "arxiv" }],
  relations: [relation],
  sources: [{ platform: "arxiv", source_record_id: "1501.00001", source_url: "https://arxiv.org/abs/1501.00001", source_status: "active", source_created_at: "2015-01-01T00:00:00Z", source_updated_at: "2026-08-01T00:00:00Z", retrieved_at: "2026-08-01T00:00:00Z" }],
  last_verified_at: "2026-08-01T00:00:00Z",
};

const subscription = {
  id: "33333333-3333-4333-8333-333333333333", name: "BCI preprints", enabled: true, subscription_type: "preprint", match_mode: "focused",
  source_platforms: ["arxiv"], journal_id: null, journal_name: null, canonical_issn: null, issns: null, source_watch_ids: [31],
  filters: [{ filter_type: "include_keyword", value: "brain-computer interface" }], taxonomy_nodes: [{ id: 31, node_type: "category", source_platform: "arxiv", source_id: "cs.HC", display_name: "Human-Computer Interaction" }],
  timezone: "UTC", daily_item_limit: 20, filter_version: 1, configuration_status: "ready",
  created_at: "2026-08-01T00:00:00Z", updated_at: "2026-08-01T00:00:00Z",
};

const categories = [
  { code: "cs.HC", display_name: "Human-Computer Interaction", group_code: "cs", group_name: "Computer Science", archive_code: null, path_label: "Computer Science · Human-Computer Interaction", active: true },
  { code: "eess.SP", display_name: "Signal Processing", group_code: "eess", group_name: "Electrical Engineering and Systems Science", archive_code: "eess", path_label: "Electrical Engineering and Systems Science · Signal Processing", active: true },
  { code: "q-bio.NC", display_name: "Neurons and Cognition", group_code: "q-bio", group_name: "Quantitative Biology", archive_code: "q-bio", path_label: "Quantitative Biology · Neurons and Cognition", active: true },
  { code: "cs.LG", display_name: "Machine Learning", group_code: "cs", group_name: "Computer Science", archive_code: null, path_label: "Computer Science · Machine Learning", active: true },
  { code: "cs.AI", display_name: "Artificial Intelligence", group_code: "cs", group_name: "Computer Science", archive_code: null, path_label: "Computer Science · Artificial Intelligence", active: true },
];

const bciSuggestion = {
  topic_id: "brain-computer-interface", display_name_en: "Brain-computer interface", display_name_zh: "脑机接口", score: 100, match_kind: "exact",
  matched_aliases: ["BCI"], ambiguous_acronym: false, warning: null,
  categories: categories.slice(0, 4).map((category) => ({ ...category, reason_zh: `推荐 ${category.code}`, reason_en: `Suggest ${category.code}` })),
  suggested_include_keywords: ["brain-computer interface", "BCI", "motor imagery"],
};

const motorSuggestion = {
  topic_id: "motor-imagery", display_name_en: "Motor imagery", display_name_zh: "运动想象", score: 100, match_kind: "exact",
  matched_aliases: ["MI"], ambiguous_acronym: true, warning: "该缩写可能有其他含义；请确认建议，并优先使用完整英文短语。",
  categories: categories.slice(1, 4).map((category) => ({ ...category, reason_zh: `推荐 ${category.code}`, reason_en: `Suggest ${category.code}` })),
  suggested_include_keywords: ["motor imagery", "EEG"],
};

async function installSharedRoutes(page: Page) {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: { id: "11111111-1111-4111-8111-111111111111", email: "reader@example.com", created_at: "2026-08-01T00:00:00Z" } }));
  await page.route("**/api/v1/auth/csrf", (route) => route.fulfill({ json: { csrf_token: "fixture-csrf" } }));
  await page.route("**/api/v1/subscriptions", async (route) => {
    if (route.request().method() === "GET") await route.fulfill({ json: { items: [subscription] } });
    else await route.fallback();
  });
  await page.route("**/api/v1/catalog/arxiv-categories?*", (route) => route.fulfill({ json: { catalog_version: "arxiv-taxonomy-2026-07-30", items: categories } }));
}

async function installTopicRoutes(page: Page) {
  await page.route("**/api/v1/catalog/arxiv-topic-suggestions", async (route) => {
    const query = route.request().postDataJSON()?.query as string | null;
    const item = query?.toLocaleLowerCase() === "mi" ? motorSuggestion : query?.includes("unknown") ? null : bciSuggestion;
    await route.fulfill({ json: {
      recommendation_version: "arxiv-topic-recommendations-2026-08-01-v1",
      category_catalog_version: "arxiv-taxonomy-2026-07-30",
      items: item ? [item] : [], direct_categories: [],
    } });
  });
}

async function applyBciSuggestion(page: Page) {
  await page.getByRole("textbox", { name: "研究方向" }).fill("BCI");
  await page.getByRole("button", { name: "生成建议" }).click();
  await expect(page.getByText("BCI 不是 arXiv 官方分类")).toBeVisible();
  await page.getByRole("button", { name: "使用建议" }).click();
  await expect(page.getByText("cs.HC · Human-Computer Interaction ×")).toBeVisible();
  await expect(page.getByRole("radio", { name: /精准筛选/ })).toBeChecked();
}

test("@arxiv expired session redirects before protected catalog requests", async ({ page }) => {
  let protectedCatalogCalls = 0;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 401, json: { detail: "Authentication required" } }));
  await page.route("**/api/v1/catalog/arxiv-*", (route) => {
    protectedCatalogCalls += 1;
    return route.fulfill({ status: 401, json: { detail: "Authentication required" } });
  });
  await page.goto("/subscriptions/preprints/new");
  await expect(page).toHaveURL(/\/login$/);
  expect(protectedCatalogCalls).toBe(0);
});

test("@arxiv topic-first BCI recommendation previews and saves explicitly", async ({ page }) => {
  await installSharedRoutes(page);
  await installTopicRoutes(page);
  let previewCalls = 0;
  await page.route("**/api/v1/subscriptions/preprints/preview", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.source_platform).toBeUndefined();
    expect(body.category_codes).toEqual(["cs.HC", "eess.SP", "q-bio.NC", "cs.LG"]);
    expect(body.match_mode).toBe("focused");
    expect(body.include_keywords).toContain("brain-computer interface");
    previewCalls += 1;
    const ready = previewCalls > 1;
    await route.fulfill({ json: {
      categories: categories.slice(0, 4), sync_state: ready ? "ready" : "partial",
      source_states: [{ platform: "arxiv", state: ready ? "ready" : "syncing", last_success_at: ready ? "2026-08-01T00:00:00Z" : null, code: null }],
      retry_after_seconds: ready ? null : 3, is_complete: ready, candidate_count: 13, match_count: 1,
      items: [{ paper: preprint, score: 8, reasons: [{ rule: "arxiv_category", taxonomy_node_id: 31, category_code: "cs.HC", category_name: "Human-Computer Interaction", score: 3 }, { rule: "title_phrase", value: "brain-computer interface", score: 5 }] }],
    } });
  });
  await page.route("**/api/v1/subscriptions/preprints", async (route) => route.fulfill({ status: 201, json: subscription }));
  await page.route(`**/api/v1/subscriptions/${subscription.id}`, async (route) => {
    if (route.request().method() === "PATCH") {
      const body = route.request().postDataJSON();
      expect(body.match_mode).toBe("broad");
      await route.fulfill({ json: { ...subscription, match_mode: "broad", filter_version: 2 } });
    } else {
      await route.fulfill({ json: subscription });
    }
  });
  await page.route(`**/api/v1/subscriptions/${subscription.id}/records?*`, (route) => route.fulfill({ json: { materialized: false, label: "当前预印本记录", total: 1, limit: 20, offset: 0, items: [preprint] } }));

  await page.goto("/subscriptions/preprints/new");
  await expect(page.getByRole("heading", { name: /先说研究方向/ })).toBeVisible();
  await applyBciSuggestion(page);
  await page.getByRole("button", { name: "预览匹配预印本" }).click();
  await expect(page.getByText("已有部分结果")).toBeVisible();
  await expect(page.getByText("预印本 · v2")).toBeVisible();
  await expect(page.getByText("分类缓存已就绪")).toBeVisible({ timeout: 7000 });
  expect(previewCalls).toBeGreaterThan(1);
  await page.screenshot({ fullPage: true, path: "../../process/features/paper-daily-mvp/reports/harness/phase-03/topic-recommendation-desktop.png" });
  await page.screenshot({ fullPage: true, path: "../../process/features/paper-daily-mvp/reports/harness/phase-03/focused-preview-desktop.png" });
  await page.getByRole("button", { name: "保存预印本发现" }).click();
  await expect(page).toHaveURL(new RegExp(`/subscriptions/${subscription.id}$`));
  await expect(page.getByText("Preprint discovery / v1")).toBeVisible();
  await page.getByRole("radio", { name: /分类覆盖/ }).click();
  await page.getByRole("button", { name: "保存并重新匹配" }).click();
  await expect(page.getByText(/设置已保存/)).toBeVisible();
});

test("@arxiv focused ready-empty preview gives a bounded adjustment path", async ({ page }) => {
  await installSharedRoutes(page);
  await installTopicRoutes(page);
  await page.route("**/api/v1/subscriptions/preprints/preview", (route) => route.fulfill({ json: {
    categories: categories.slice(0, 4), sync_state: "ready", source_states: [{ platform: "arxiv", state: "ready", last_success_at: "2026-08-01T00:00:00Z", code: null }],
    retry_after_seconds: null, is_complete: true, candidate_count: 13, match_count: 0, items: [],
  } }));
  await page.goto("/subscriptions/preprints/new");
  await applyBciSuggestion(page);
  await page.getByRole("button", { name: "预览匹配预印本" }).click();
  await expect(page.getByText("分类缓存已就绪")).toBeVisible();
  await expect(page.getByText("当前没有符合规则的预印本")).toBeVisible();
});

test("@arxiv failed preview is explicit and does not invent results", async ({ page }) => {
  await installSharedRoutes(page);
  await installTopicRoutes(page);
  await page.route("**/api/v1/subscriptions/preprints/preview", (route) => route.fulfill({ json: {
    categories: categories.slice(0, 4), sync_state: "failed", source_states: [{ platform: "arxiv", state: "failed", last_success_at: null, code: "arxiv_protocol" }],
    retry_after_seconds: null, is_complete: false, candidate_count: 0, match_count: 0, items: [],
  } }));
  await page.goto("/subscriptions/preprints/new");
  await applyBciSuggestion(page);
  await page.getByRole("button", { name: "预览匹配预印本" }).click();
  await expect(page.getByText("同步失败")).toBeVisible();
  await expect(page.getByText(preprint.title)).toHaveCount(0);
});

test("@arxiv disabled live source is explained without a false retry promise", async ({ page }) => {
  await installSharedRoutes(page);
  await installTopicRoutes(page);
  await page.route("**/api/v1/subscriptions/preprints/preview", (route) => route.fulfill({ json: {
    categories: categories.slice(0, 4), sync_state: "failed", source_states: [{ platform: "arxiv", state: "failed", last_success_at: null, code: "arxiv_configuration" }],
    retry_after_seconds: null, is_complete: false, candidate_count: 0, match_count: 0, items: [],
  } }));
  await page.goto("/subscriptions/preprints/new");
  await applyBciSuggestion(page);
  await page.getByRole("button", { name: "预览匹配预印本" }).click();
  await expect(page.getByText("arXiv 同步当前不可用")).toBeVisible();
  await expect(page.getByText("当前没有可预览的 arXiv 数据")).toBeVisible();
  await expect(page.getByText("结果可能继续增加")).toHaveCount(0);
});

test("@arxiv unknown intent recovers through complete official browse on mobile", async ({ page }) => {
  await installSharedRoutes(page);
  await installTopicRoutes(page);
  await page.goto("/subscriptions/preprints/new");
  await page.getByRole("textbox", { name: "研究方向" }).fill("unknown-specialty");
  await page.getByRole("button", { name: "生成建议" }).click();
  await expect(page.getByText("没有直接对应的主题建议。")).toBeVisible();
  await page.getByText("浏览全部 arXiv 官方分类").click();
  await page.getByLabel("筛选官方分类").fill("cs.AI");
  await page.getByRole("button", { name: /cs.AI.*Artificial Intelligence/ }).click();
  await expect(page.getByText("cs.AI · Artificial Intelligence ×")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  const overflows = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflows).toBe(false);
  await page.screenshot({ fullPage: true, path: "../../process/features/paper-daily-mvp/reports/harness/phase-03/category-browser-mobile.png" });
});

test("@arxiv Chinese intent returns the same editable BCI guidance", async ({ page }) => {
  await installSharedRoutes(page);
  await installTopicRoutes(page);
  await page.goto("/subscriptions/preprints/new");
  await page.getByRole("textbox", { name: "研究方向" }).fill("脑机接口");
  await page.getByRole("button", { name: "生成建议" }).click();
  await expect(page.getByText("BCI 不是 arXiv 官方分类")).toBeVisible();
  await expect(page.getByRole("heading", { name: "脑机接口" })).toBeVisible();
  await page.getByRole("button", { name: "使用建议" }).click();
  await expect(page.getByText("cs.HC · Human-Computer Interaction ×")).toBeVisible();
});

test("@arxiv ambiguous MI recommendation requires confirmation", async ({ page }) => {
  await installSharedRoutes(page);
  await installTopicRoutes(page);
  await page.goto("/subscriptions/preprints/new");
  await page.getByRole("textbox", { name: "研究方向" }).fill("MI");
  await page.getByRole("button", { name: "生成建议" }).click();
  await expect(page.getByText(/该缩写可能有其他含义/)).toBeVisible();
  await expect(page.getByText("motor imagery", { exact: true })).toBeVisible();
  await expect(page.getByText("cs.HC · Human-Computer Interaction ×")).toHaveCount(0);
});

test("@arxiv mixed feed and detail preserve revision, relation, attribution, and mobile layout", async ({ page }) => {
  await installSharedRoutes(page);
  const feedItem = { paper: preprint, selected_revision: { id: 1, version_number: 1, version_label: "v1", submitted_at: "2015-01-01T00:00:00Z" }, matches: [{ subscription_id: subscription.id, subscription_name: subscription.name, score: 8, reasons: [{ rule: "arxiv_category", taxonomy_node_id: 31, category_code: "cs.HC", category_name: "Human-Computer Interaction", score: 3 }] }] };
  await page.route("**/api/v1/feeds/latest?*", (route) => route.fulfill({ json: { status: "ready", feed_dates: ["2026-08-01"], retry_after_seconds: null, items: [feedItem] } }));
  await page.route("**/api/v1/papers/81", (route) => route.fulfill({ json: preprint }));

  await page.goto(`/feeds?subscription_id=${subscription.id}`);
  await expect(page.getByText("入选日报时 v1 · 当前 v2")).toBeVisible();
  await expect(page.getByText("已有正式版本")).toBeVisible();
  await expect(page.getByRole("link", { name: "arXiv 官方页面 ↗" })).toHaveAttribute("href", "https://arxiv.org/abs/1501.00001");
  await page.getByRole("link", { name: preprint.title }).click();
  await expect(page.getByText("首次提交")).toBeVisible();
  await expect(page.getByText("最近修订")).toBeVisible();
  await expect(page.getByRole("link", { name: "打开 arXiv 官方页面 ↗" })).toHaveAttribute("href", "https://arxiv.org/abs/1501.00001");
  await expect(page.getByText("Thank you to arXiv for use of its open access interoperability.")).toBeVisible();
  await expect(page.getByRole("link", { name: /PDF|摘要/ })).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)).toBe(false);
});
