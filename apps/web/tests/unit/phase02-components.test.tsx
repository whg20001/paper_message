import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { components } from "@paper-daily/api-client";

import { FeedStatus } from "@/components/feeds/feed-status";
import { MatchReason } from "@/components/papers/match-reason";
import { PaperCard } from "@/components/papers/paper-card";

type Paper = components["schemas"]["PaperResponse"];

const openAlexPaper: Paper = {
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

describe("Phase 02 presentation components", () => {
  afterEach(cleanup);

  it("renders an OpenAlex-only paper without fabricating a DOI", () => {
    render(<PaperCard paper={openAlexPaper} />);
    expect(screen.getByRole("link", { name: "OpenAlex 记录 ↗" })).toHaveAttribute("href", "https://openalex.org/W123456");
    expect(screen.queryByText("DOI 官方页 ↗")).not.toBeInTheDocument();
    expect(screen.getByText("Machine Learning")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "查看记录 ↗" })).toHaveAttribute("href", "https://openalex.org/W123456");
  });

  it("renders bounded server-generated match reasons", () => {
    render(<MatchReason score={11} reasons={[{ rule: "title_phrase", value: "machine learning", score: 5 }, { rule: "taxonomy", taxonomy_node_id: 7, score: 3 }]} />);
    expect(screen.getByLabelText("匹配分数 11")).toBeInTheDocument();
    expect(screen.getByText("machine learning +5")).toBeInTheDocument();
    expect(screen.getByText("领域节点 7 +3")).toBeInTheDocument();
  });

  it("distinguishes partial feed state without hiding ready items", () => {
    render(<FeedStatus status="partial" />);
    expect(screen.getByText("部分日报已就绪")).toBeInTheDocument();
    expect(screen.getByText("可先阅读当前结果，其余订阅仍在生成。")).toBeInTheDocument();
  });
});
