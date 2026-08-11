import Link from "next/link";

import type { components } from "@paper-daily/api-client";

type Relation = components["schemas"]["PaperRelationResponse"];

export function PaperRelations({ relations, compact = false }: { relations: Relation[]; compact?: boolean }) {
  if (relations.length === 0) return null;
  return (
    <section className={compact ? "paper-relations compact" : "paper-relations"} aria-label="论文版本关系">
      {!compact ? <h2>预印本与正式版本</h2> : null}
      <ul>
        {relations.map((relation) => {
          const confirmed = relation.status === "confirmed";
          const label = confirmed
            ? relation.direction === "outbound" ? "已有正式版本" : "关联预印本"
            : "可能的正式版本（未确认）";
          return (
            <li key={`${relation.direction}-${relation.related_paper.id}`}>
              <span className={confirmed ? "relation-state confirmed" : "relation-state"}>{label}</span>
              <Link href={`/papers/${relation.related_paper.id}`}>{relation.related_paper.title}</Link>
              {!compact ? <small>证据：{relation.evidence.method === "arxiv_doi" ? "arXiv 提供 DOI" : "题名、作者与年份候选"} · 置信度 {Math.round(relation.confidence * 100)}%</small> : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
