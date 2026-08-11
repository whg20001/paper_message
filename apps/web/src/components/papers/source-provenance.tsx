import type { components } from "@paper-daily/api-client";

type Source = components["schemas"]["SourceEvidenceResponse"];

const labels: Record<string, string> = { crossref: "出版书目", openalex: "学术索引", arxiv: "预印本来源" };

export function SourceProvenance({ sources, compact = false }: { sources: Source[]; compact?: boolean }) {
  if (sources.length === 0) return null;
  return <div className={compact ? "provenance compact" : "provenance"}><p>来源证据</p><ul>{sources.map((source) => <li key={`${source.platform}-${source.source_record_id}`}><span><strong>{labels[source.platform] ?? source.platform}</strong><small>{source.source_status === "deleted" ? "来源已标记删除 · " : ""}核验于 {new Date(source.retrieved_at).toLocaleDateString("zh-CN")}</small></span><a href={source.source_url} rel="noreferrer" target="_blank">查看记录 ↗</a></li>)}</ul></div>;
}
