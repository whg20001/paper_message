"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { apiClient, publicApiError } from "@/lib/api";

type Paper = components["schemas"]["PaperResponse"];

export function PaperDetail({ paperId }: { paperId: number }) {
  const router = useRouter();
  const [paper, setPaper] = useState<Paper | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void apiClient().GET("/api/v1/papers/{paper_id}", {
      params: { path: { paper_id: paperId } },
      cache: "no-store",
    }).then((result) => {
      if (result.response.status === 401) {
        router.replace("/login");
      } else if (result.data) {
        setPaper(result.data);
      } else {
        setError(publicApiError(result.error, "无法加载论文详情。"));
      }
    }).catch(() => setError("无法加载论文详情。"));
  }, [paperId, router]);

  if (error) {
    return <main className="detail-shell"><div className="error-panel" role="alert"><p>{error}</p></div></main>;
  }
  if (!paper) {
    return <main className="detail-shell"><p className="status-message">正在加载书目详情…</p></main>;
  }
  return (
    <main className="detail-shell">
      <nav className="breadcrumb"><Link href="/subscriptions">← 返回订阅</Link></nav>
      <article className="paper-detail">
        <p className="eyebrow">BIBLIOGRAPHIC RECORD</p>
        <h1>{paper.title}</h1>
        <p className="detail-authors">
          {paper.authors.length > 0 ? paper.authors.map((author) => author.display_name).join(" · ") : "作者未提供"}
        </p>
        <dl className="metadata-grid">
          <div><dt>期刊</dt><dd>{paper.container_title ?? "未提供"}</dd></div>
          <div><dt>发表日期</dt><dd>{paper.published_online_date ?? paper.published_print_date ?? paper.published_date ?? paper.issued_date ?? "未提供"}</dd></div>
          <div><dt>卷 / 期</dt><dd>{[paper.volume, paper.issue].filter(Boolean).join(" / ") || "未提供"}</dd></div>
          <div><dt>页码 / 文章号</dt><dd>{paper.pages ?? paper.article_number ?? "未提供"}</dd></div>
          <div><dt>DOI</dt><dd>{paper.doi}</dd></div>
          <div><dt>最近核验</dt><dd>{new Date(paper.last_verified_at).toLocaleString("zh-CN")}</dd></div>
        </dl>
        {paper.subjects.length > 0 ? (
          <section className="subject-section"><h2>Crossref 主题</h2><div className="tag-row">{paper.subjects.map((subject) => <span className="data-tag" key={subject}>{subject}</span>)}</div></section>
        ) : null}
        <section className="source-section">
          <h2>来源证据</h2>
          {paper.sources.map((source) => (
            <div className="source-row" key={`${source.platform}-${source.source_record_id}`}>
              <strong>{source.platform}</strong>
              <span>{source.source_record_id}</span>
              <time dateTime={source.retrieved_at}>{new Date(source.retrieved_at).toLocaleString("zh-CN")}</time>
            </div>
          ))}
        </section>
        <a className="primary-link large" href={paper.official_url} target="_blank" rel="noreferrer">打开 DOI 官方页面 ↗</a>
        <p className="compliance-note">本页仅显示公开书目元数据，不保存或展示摘要、正文、图表及 PDF。</p>
      </article>
    </main>
  );
}
