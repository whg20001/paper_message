import Link from "next/link";

import type { components } from "@paper-daily/api-client";

import { SourceProvenance } from "@/components/papers/source-provenance";

type Paper = components["schemas"]["PaperResponse"];

export function PaperCard({ paper }: { paper: Paper }) {
  const date = paper.published_online_date ?? paper.published_print_date ?? paper.published_date ?? paper.issued_date;
  const topicNames = paper.topics.map((topic) => topic.topic_name);
  const keywordNames = paper.keywords.filter((keyword) => keyword.source_platform === "openalex").map((keyword) => keyword.value);
  const labels = [...new Set([...topicNames, ...keywordNames])].slice(0, 5);
  return (
    <article className="paper-card">
      <div className="paper-meta"><span>{date ?? "日期未提供"}</span><span>{paper.work_type ?? "work"}</span></div>
      <h2><Link href={`/papers/${paper.id}`}>{paper.title}</Link></h2>
      <p className="author-line">{paper.authors.length > 0 ? paper.authors.map((author) => author.display_name).join(" · ") : "作者未提供"}</p>
      <p className="journal-line">{[paper.container_title, paper.volume && `Vol. ${paper.volume}`, paper.issue && `No. ${paper.issue}`].filter(Boolean).join(" · ") || "期刊信息待核验"}</p>
      {labels.length > 0 ? <div className="tag-row paper-labels">{labels.map((label) => <span className="data-tag taxonomy" key={label}>{label}</span>)}</div> : null}
      <SourceProvenance compact sources={paper.sources} />
      <div className="paper-actions"><Link className="secondary-link" href={`/papers/${paper.id}`}>查看书目详情</Link><a className="doi-link" href={paper.official_url} target="_blank" rel="noreferrer">{paper.doi ? "DOI 官方页 ↗" : "OpenAlex 记录 ↗"}</a></div>
    </article>
  );
}
