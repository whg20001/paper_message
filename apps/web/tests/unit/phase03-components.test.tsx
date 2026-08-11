import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { components } from "@paper-daily/api-client";

import { MatchReason } from "@/components/papers/match-reason";
import { PaperCard } from "@/components/papers/paper-card";
import { PaperRelations } from "@/components/papers/paper-relations";
import { ArxivTopicRecommendations } from "@/components/subscriptions/arxiv-topic-recommendations";
import { PreprintMatchModeControl } from "@/components/subscriptions/preprint-match-mode";
import {
  mergeRecommendationSelection,
  preprintSyncCopy,
} from "@/components/subscriptions/preprint-subscription-wizard";

const topicPost = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({
  apiClient: () => ({ POST: topicPost }),
  publicApiError: () => "fixture error",
}));

type Paper = components["schemas"]["PaperResponse"];
type Relation = components["schemas"]["PaperRelationResponse"];
type Category = components["schemas"]["ArxivCategoryResponse"];

const confirmedRelation: Relation = { direction: "outbound", relation_type: "published_as", status: "confirmed", confidence: 1, evidence: { method: "arxiv_doi", doi: "10.1000/example", exact_title: null, author_match: null, year_delta: null }, related_paper: { id: 82, title: "Formal publication", record_kind: "journal_article", doi: "10.1000/example", arxiv_id: null, official_url: "https://doi.org/10.1000/example" } };

const preprint: Paper = {
  id: 81,
  record_kind: "preprint",
  doi: null,
  arxiv_id: "1501.00001",
  current_revision: { id: 2, version_number: 2, version_label: "v2", submitted_at: "2015-01-02T00:00:00Z" },
  first_submitted_at: "2015-01-01T00:00:00Z",
  latest_revision_at: "2015-01-02T00:00:00Z",
  title: "Safe preprint relation title",
  container_title: null,
  work_type: "preprint",
  issued_date: "2015-01-01",
  published_date: null,
  published_online_date: null,
  published_print_date: null,
  volume: null,
  issue: null,
  pages: null,
  article_number: null,
  official_url: "https://arxiv.org/abs/1501.00001",
  authors: [{ order: 0, display_name: "Ada Lovelace", orcid: null, affiliation: null, source_platform: "arxiv" }],
  subjects: [],
  keywords: [],
  topics: [],
  categories: [{ taxonomy_node_id: 31, code: "cs.AI", display_name: "Artificial Intelligence", group_name: "Computer Science", archive_code: null, path_label: "Computer Science · Artificial Intelligence", source_platform: "arxiv" }],
  relations: [confirmedRelation],
  sources: [{ platform: "arxiv", source_record_id: "1501.00001", source_url: "https://arxiv.org/abs/1501.00001", source_status: "active", source_created_at: "2015-01-01T00:00:00Z", source_updated_at: "2026-08-01T00:00:00Z", retrieved_at: "2026-08-01T00:00:00Z" }],
  last_verified_at: "2026-08-01T00:00:00Z",
};

describe("Phase 03 preprint presentation", () => {
  afterEach(cleanup);

  it("labels a preprint and exposes only the official abs page", () => {
    render(<PaperCard paper={preprint} selectedRevision={{ id: 1, version_number: 1, version_label: "v1", submitted_at: "2015-01-01T00:00:00Z" }} />);
    expect(screen.getByText("预印本 · v2")).toBeInTheDocument();
    expect(screen.getByText("入选日报时 v1 · 当前 v2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "arXiv 官方页面 ↗" })).toHaveAttribute("href", "https://arxiv.org/abs/1501.00001");
    expect(screen.queryByText(/PDF/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/摘要/)).not.toBeInTheDocument();
    expect(screen.getByText("Thank you to arXiv for use of its open access interoperability.")).toBeInTheDocument();
  });

  it("renders confirmed and candidate relation wording without hiding the target", () => {
    render(<PaperRelations relations={[confirmedRelation, { ...confirmedRelation, status: "candidate", confidence: 0.6, related_paper: { ...confirmedRelation.related_paper, id: 83, title: "Possible formal version" } }]} />);
    expect(screen.getByText("已有正式版本")).toBeInTheDocument();
    expect(screen.getByText("可能的正式版本（未确认）")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Formal publication" })).toHaveAttribute("href", "/papers/82");
  });

  it("applies a topic recommendation only after explicit confirmation", async () => {
    topicPost.mockResolvedValue({
      data: {
        recommendation_version: "arxiv-topic-recommendations-2026-08-01-v1",
        category_catalog_version: "arxiv-taxonomy-2026-07-30",
        items: [{
          topic_id: "brain-computer-interface",
          display_name_en: "Brain-computer interface",
          display_name_zh: "脑机接口",
          score: 100,
          match_kind: "featured",
          matched_aliases: [],
          ambiguous_acronym: false,
          warning: null,
          categories: [{ code: "cs.HC", display_name: "Human-Computer Interaction", group_code: "cs", group_name: "Computer Science", archive_code: null, path_label: "Computer Science · Human-Computer Interaction", active: true, reason_zh: "覆盖脑机交互。", reason_en: "Covers BCI." }],
          suggested_include_keywords: ["brain-computer interface", "BCI"],
        }],
        direct_categories: [],
      },
      error: undefined,
      response: { status: 200 },
    });
    const apply = vi.fn((categories: Category[], keywords: string[]): string | null => {
      void categories;
      void keywords;
      return null;
    });
    render(<ArxivTopicRecommendations onAddCategory={() => null} onApply={apply} onUnauthorized={() => undefined} selectedCategoryCodes={new Set()} />);
    expect(apply).not.toHaveBeenCalled();
    expect(await screen.findByText("脑机接口")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "使用建议" }));
    expect(apply).toHaveBeenCalledTimes(1);
    const applied = apply.mock.calls[0];
    expect(applied).toBeDefined();
    expect(applied?.[0].map((item) => item.code)).toEqual(["cs.HC"]);
    expect(applied?.[1]).toEqual(["brain-computer interface", "BCI"]);
    await waitFor(() => expect(screen.getByRole("button", { name: "已应用，可继续编辑" })).toBeDisabled());
  });

  it("deduplicates recommendation state and refuses partial overflow", () => {
    const category: Category = { code: "cs.HC", display_name: "Human-Computer Interaction", group_code: "cs", group_name: "Computer Science", archive_code: null, path_label: "Computer Science · Human-Computer Interaction", active: true };
    const additional: Category = { ...category, code: "eess.SP", display_name: "Signal Processing", group_code: "eess", group_name: "Electrical Engineering", archive_code: "eess", path_label: "Electrical Engineering · Signal Processing" };
    const merged = mergeRecommendationSelection(
      [category],
      ["BCI"],
      [category, additional],
      ["bci", "motor imagery"],
    );
    expect(merged.error).toBeNull();
    expect(merged.categories.map((item) => item.code)).toEqual(["cs.HC", "eess.SP"]);
    expect(merged.keywords).toEqual(["BCI", "motor imagery"]);

    const full = Array.from({ length: 20 }, (_, index) => `keyword-${index}`);
    const overflow = mergeRecommendationSelection([category], full, [additional], ["new keyword"]);
    expect(overflow.error).toMatch(/超过/);
    expect(overflow.categories).toEqual([category]);
    expect(overflow.keywords).toEqual(full);
  });

  it("describes a disabled arXiv source as terminal instead of promising more results", () => {
    const copy = preprintSyncCopy({
      sync_state: "failed",
      is_complete: false,
      source_states: [{
        platform: "arxiv",
        state: "failed",
        last_success_at: null,
        code: "arxiv_configuration",
      }],
    });
    expect(copy.sourceUnavailable).toBe(true);
    expect(copy.label).toBe("arXiv 同步当前不可用");
    expect(copy.detail).not.toMatch(/继续增加/);
    expect(copy.emptyDetail).toMatch(/数据源可用后/);
  });

  it("explains focused and broad matching without hiding the label requirement", () => {
    const change = vi.fn();
    render(<PreprintMatchModeControl includeCount={0} onChange={change} value="focused" />);
    expect(screen.getByText(/精准筛选至少需要一个包含标签/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: /分类覆盖/ }));
    expect(change).toHaveBeenCalledWith("broad");
  });

  it("renders a source-specific category reason", () => {
    render(<MatchReason score={3} reasons={[{ rule: "arxiv_category", taxonomy_node_id: 31, category_code: "cs.AI", category_name: "Artificial Intelligence", score: 3 }]} />);
    expect(screen.getByText("预印本分类")).toBeInTheDocument();
    expect(screen.getByText("cs.AI · Artificial Intelligence +3")).toBeInTheDocument();
  });
});
