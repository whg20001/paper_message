import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { components } from "@paper-daily/api-client";

import { PaperCard } from "@/components/papers/paper-card";

type Paper = components["schemas"]["PaperResponse"];

const paper: Paper = {
  id: 1,
  record_kind: "journal_article",
  doi: "10.1000/example",
  arxiv_id: null,
  current_revision: null,
  first_submitted_at: null,
  latest_revision_at: null,
  title: "Allowed bibliographic title",
  container_title: "Example Journal",
  work_type: "journal-article",
  issued_date: "2026-07",
  published_date: null,
  published_online_date: "2026-07-31",
  published_print_date: null,
  volume: "3",
  issue: "2",
  pages: "1-9",
  article_number: null,
  official_url: "https://doi.org/10.1000/example",
  authors: [{ order: 0, display_name: "Ada Lovelace", orcid: null, affiliation: null, source_platform: "crossref" }],
  subjects: ["Research"],
  keywords: [{ value: "Research", keyword_type: "subject", source_platform: "crossref" }],
  topics: [],
  categories: [],
  relations: [],
  sources: [
    {
      platform: "crossref",
      source_record_id: "10.1000/example",
      source_url: "https://doi.org/10.1000/example",
      source_status: "active",
      source_created_at: null,
      source_updated_at: null,
      retrieved_at: "2026-07-31T00:00:00Z",
    },
  ],
  last_verified_at: "2026-07-31T00:00:00Z",
};

describe("PaperCard", () => {
  afterEach(cleanup);

  it("renders allowed metadata and an official DOI target", () => {
    render(<PaperCard paper={paper} />);
    expect(screen.getByRole("link", { name: "Allowed bibliographic title" })).toHaveAttribute(
      "href",
      "/papers/1",
    );
    expect(screen.getByRole("link", { name: "DOI 官方页 ↗" })).toHaveAttribute(
      "href",
      "https://doi.org/10.1000/example",
    );
    expect(screen.queryByText(/abstract/i)).not.toBeInTheDocument();
  });
});
