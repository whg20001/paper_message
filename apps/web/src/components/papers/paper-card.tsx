import Link from "next/link";

import type { components } from "@paper-daily/api-client";

type Paper = components["schemas"]["PaperResponse"];

export function PaperCard({ paper }: { paper: Paper }) {
  const date = paper.published_online_date ?? paper.published_print_date ?? paper.published_date ?? paper.issued_date;
  return (
    <article className="paper-card">
      <div className="paper-meta">
        <span>{date ?? "日期未提供"}</span>
        <span>{paper.work_type ?? "work"}</span>
      </div>
      <h2><Link href={`/papers/${paper.id}`}>{paper.title}</Link></h2>
      <p className="author-line">
        {paper.authors.length > 0 ? paper.authors.map((author) => author.display_name).join(" · ") : "作者未提供"}
      </p>
      <p className="journal-line">
        {[paper.container_title, paper.volume && `Vol. ${paper.volume}`, paper.issue && `No. ${paper.issue}`]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <div className="paper-actions">
        <Link className="secondary-link" href={`/papers/${paper.id}`}>查看书目详情</Link>
        <a className="doi-link" href={paper.official_url} target="_blank" rel="noreferrer">DOI ↗</a>
      </div>
    </article>
  );
}
