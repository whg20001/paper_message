"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { SourceProvenance } from "@/components/papers/source-provenance";
import { apiClient, publicApiError } from "@/lib/api";

type Paper = components["schemas"]["PaperResponse"];

export function PaperDetail({ paperId }: { paperId: number }) {
  const router = useRouter();
  const [paper, setPaper] = useState<Paper | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void apiClient().GET("/api/v1/papers/{paper_id}", { params: { path: { paper_id: paperId } }, cache: "no-store" }).then((result) => {
      if (result.response.status === 401) router.replace("/login");
      else if (result.data) setPaper(result.data);
      else setError(publicApiError(result.error, "无法加载论文详情。"));
    }).catch(() => setError("无法加载论文详情。"));
  }, [paperId, router]);

  if (error) return <main className="detail-shell" id="main-content"><DashboardNav /><div className="error-panel" role="alert"><strong>书目记录不可用</strong><p>{error}</p></div></main>;
  if (!paper) return <main className="detail-shell" id="main-content"><DashboardNav /><div className="detail-skeleton" aria-label="正在加载书目详情" role="status"><i /><span /><b /></div></main>;
  const publicationDate = paper.published_online_date ?? paper.published_print_date ?? paper.published_date ?? paper.issued_date;
  return (
    <main className="detail-shell" id="main-content">
      <DashboardNav />
      <nav className="breadcrumb"><Link href="/feeds">← 返回日报</Link></nav>
      <article className="paper-detail">
        <p className="section-kicker">Bibliographic record / {paper.id}</p>
        <h1>{paper.title}</h1>
        <p className="detail-authors">{paper.authors.length > 0 ? paper.authors.map((author) => author.display_name).join(" · ") : "作者未提供"}</p>
        <dl className="metadata-grid">
          <div><dt>期刊</dt><dd>{paper.container_title ?? "未提供"}</dd></div>
          <div><dt>发表日期</dt><dd>{publicationDate ?? "未提供"}</dd></div>
          <div><dt>卷 / 期</dt><dd>{[paper.volume, paper.issue].filter(Boolean).join(" / ") || "未提供"}</dd></div>
          <div><dt>页码 / 文章号</dt><dd>{paper.pages ?? paper.article_number ?? "未提供"}</dd></div>
          <div><dt>DOI</dt><dd>{paper.doi ?? "未分配 DOI"}</dd></div>
          <div><dt>最近核验</dt><dd>{new Date(paper.last_verified_at).toLocaleString("zh-CN")}</dd></div>
        </dl>
        {paper.topics.length > 0 ? <section className="subject-section"><h2>领域层级</h2><div className="topic-evidence-list">{paper.topics.map((topic) => <div key={`${topic.source_platform}-${topic.topic_id}`}><strong>{topic.topic_name}</strong><span>{topic.domain_name} / {topic.field_name} / {topic.subfield_name}</span>{topic.score === null ? null : <small>相关度 {topic.score.toFixed(2)}</small>}</div>)}</div></section> : null}
        {paper.keywords.length > 0 || paper.subjects.length > 0 ? <section className="subject-section"><h2>公开标签</h2><div className="tag-row">{[...new Set([...paper.subjects, ...paper.keywords.map((item) => item.value)])].map((label) => <span className="data-tag" key={label}>{label}</span>)}</div></section> : null}
        <section className="source-section"><SourceProvenance sources={paper.sources} /></section>
        <a className="primary-link large" href={paper.official_url} target="_blank" rel="noreferrer">{paper.doi ? "打开 DOI 官方页面 ↗" : "打开 OpenAlex 记录 ↗"}</a>
        <p className="compliance-note">本页仅显示公开书目元数据与服务器生成的来源链接，不保存或展示摘要、正文、图表及 PDF。</p>
      </article>
    </main>
  );
}
