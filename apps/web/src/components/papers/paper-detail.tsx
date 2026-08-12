"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { PaperRelations } from "@/components/papers/paper-relations";
import { PreprintBadge } from "@/components/papers/preprint-badge";
import { SourceProvenance } from "@/components/papers/source-provenance";
import { ArxivAttribution } from "@/components/sources/arxiv-attribution";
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

  const preprint = paper.record_kind === "preprint";
  const publicationDate = paper.published_online_date ?? paper.published_print_date ?? paper.published_date ?? paper.issued_date;
  return (
    <main className="detail-shell" id="main-content">
      <DashboardNav />
      <nav className="breadcrumb"><Link href="/feeds">← 返回日报</Link></nav>
      <article className={`paper-detail ${preprint ? "preprint-detail" : ""}`}>
        <div className="detail-kicker-row"><p className="section-kicker">Bibliographic record / {paper.id}</p>{preprint ? <PreprintBadge version={paper.current_revision?.version_label} /> : null}</div>
        <h1>{paper.title}</h1>
        <p className="detail-authors">{paper.authors.length > 0 ? paper.authors.map((author) => author.display_name).join(" · ") : "作者未提供"}</p>
        {preprint ? <PreprintMetadata paper={paper} /> : <JournalMetadata paper={paper} publicationDate={publicationDate} />}
        {paper.categories.length > 0 ? <section className="subject-section"><h2>预印本研究分类</h2><div className="topic-evidence-list">{paper.categories.map((category) => <div key={category.code}><strong>{category.code} · {category.display_name}</strong><span>{category.path_label}</span></div>)}</div></section> : null}
        {paper.topics.length > 0 ? <section className="subject-section"><h2>领域层级</h2><div className="topic-evidence-list">{paper.topics.map((topic) => <div key={`${topic.source_platform}-${topic.topic_id}`}><strong>{topic.topic_name}</strong><span>{topic.domain_name} / {topic.field_name} / {topic.subfield_name}</span>{topic.score === null ? null : <small>相关度 {topic.score.toFixed(2)}</small>}</div>)}</div></section> : null}
        {paper.keywords.length > 0 || paper.subjects.length > 0 ? <section className="subject-section"><h2>公开标签</h2><div className="tag-row">{[...new Set([...paper.subjects, ...paper.keywords.map((item) => item.value)])].map((label) => <span className="data-tag" key={label}>{label}</span>)}</div></section> : null}
        <PaperRelations relations={paper.relations} />
        <section className="source-section"><SourceProvenance sources={paper.sources} /></section>
        {preprint ? <ArxivAttribution /> : null}
        <div className="detail-actions"><a className="primary-link large" href={paper.official_url} target="_blank" rel="noreferrer">{preprint ? "打开 arXiv 官方页面 ↗" : paper.doi ? "打开 DOI 官方页面 ↗" : "打开 OpenAlex 记录 ↗"}</a><Link className="secondary-link large" href={`/corrections?paper_id=${paper.id}`}>报告书目信息问题</Link></div>
        <p className="compliance-note">本页仅显示公开书目元数据与服务器生成的来源链接，不保存或展示摘要、正文、图表及 PDF。</p>
      </article>
    </main>
  );
}

function PreprintMetadata({ paper }: { paper: Paper }) {
  return <dl className="metadata-grid"><div><dt>记录类型</dt><dd>预印本</dd></div><div><dt>arXiv ID</dt><dd>{paper.arxiv_id ?? "未提供"}</dd></div><div><dt>首次提交</dt><dd>{paper.first_submitted_at ? new Date(paper.first_submitted_at).toLocaleString("zh-CN") : "未提供"}</dd></div><div><dt>最近修订</dt><dd>{paper.latest_revision_at ? new Date(paper.latest_revision_at).toLocaleString("zh-CN") : "未提供"}</dd></div><div><dt>当前版本</dt><dd>{paper.current_revision?.version_label ?? "未提供"}</dd></div><div><dt>最近核验</dt><dd>{new Date(paper.last_verified_at).toLocaleString("zh-CN")}</dd></div></dl>;
}

function JournalMetadata({ paper, publicationDate }: { paper: Paper; publicationDate: string | null }) {
  return <dl className="metadata-grid"><div><dt>记录类型</dt><dd>{paper.record_kind === "journal_article" ? "期刊论文" : "书目记录"}</dd></div><div><dt>期刊</dt><dd>{paper.container_title ?? "未提供"}</dd></div><div><dt>发表日期</dt><dd>{publicationDate ?? "未提供"}</dd></div><div><dt>卷 / 期</dt><dd>{[paper.volume, paper.issue].filter(Boolean).join(" / ") || "未提供"}</dd></div><div><dt>页码 / 文章号</dt><dd>{paper.pages ?? paper.article_number ?? "未提供"}</dd></div><div><dt>DOI</dt><dd>{paper.doi ?? "未分配 DOI"}</dd></div><div><dt>最近核验</dt><dd>{new Date(paper.last_verified_at).toLocaleString("zh-CN")}</dd></div></dl>;
}
