import Link from "next/link";

import type { components } from "@paper-daily/api-client";

import { PaperRelations } from "@/components/papers/paper-relations";
import { PreprintBadge } from "@/components/papers/preprint-badge";
import { SourceProvenance } from "@/components/papers/source-provenance";
import { ArxivAttribution } from "@/components/sources/arxiv-attribution";

type Paper = components["schemas"]["PaperResponse"];
type Revision = components["schemas"]["PaperRevisionResponse"];

export function PaperCard({ paper, selectedRevision }: { paper: Paper; selectedRevision?: Revision | null | undefined }) {
  const preprint = paper.record_kind === "preprint";
  const date = preprint
    ? paper.first_submitted_at?.slice(0, 10)
    : paper.published_online_date ?? paper.published_print_date ?? paper.published_date ?? paper.issued_date;
  const topicNames = paper.topics.map((topic) => topic.topic_name);
  const categoryNames = paper.categories.map((category) => category.code);
  const keywordNames = paper.keywords.filter((keyword) => keyword.source_platform === "openalex").map((keyword) => keyword.value);
  const labels = [...new Set([...categoryNames, ...topicNames, ...keywordNames])].slice(0, 5);
  const linkLabel = preprint ? "arXiv 官方页面 ↗" : paper.doi ? "DOI 官方页 ↗" : "OpenAlex 记录 ↗";
  return (
    <article className={`paper-card ${preprint ? "preprint-card" : ""}`}>
      <div className="paper-meta">
        <span>{preprint ? `首次提交 ${date ?? "未提供"}` : date ?? "日期未提供"}</span>
        {preprint ? <PreprintBadge version={paper.current_revision?.version_label} /> : <span>{paper.work_type ?? "work"}</span>}
      </div>
      <h2><Link href={`/papers/${paper.id}`}>{paper.title}</Link></h2>
      <p className="author-line">{paper.authors.length > 0 ? paper.authors.map((author) => author.display_name).join(" · ") : "作者未提供"}</p>
      <p className="journal-line">{preprint ? `arXiv ${paper.arxiv_id ?? "标识待核验"}${paper.latest_revision_at ? ` · 最近修订 ${paper.latest_revision_at.slice(0, 10)}` : ""}` : [paper.container_title, paper.volume && `Vol. ${paper.volume}`, paper.issue && `No. ${paper.issue}`].filter(Boolean).join(" · ") || "期刊信息待核验"}</p>
      {selectedRevision && selectedRevision.version_label !== paper.current_revision?.version_label ? <p className="revision-snapshot">入选日报时 {selectedRevision.version_label} · 当前 {paper.current_revision?.version_label}</p> : null}
      {labels.length > 0 ? <div className="tag-row paper-labels">{labels.map((label) => <span className="data-tag taxonomy" key={label}>{label}</span>)}</div> : null}
      <PaperRelations compact relations={paper.relations} />
      <SourceProvenance compact sources={paper.sources} />
      {preprint ? <ArxivAttribution compact /> : null}
      <div className="paper-actions"><Link className="secondary-link" href={`/papers/${paper.id}`}>查看书目详情</Link><a className="doi-link" href={paper.official_url} target="_blank" rel="noreferrer">{linkLabel}</a></div>
    </article>
  );
}
