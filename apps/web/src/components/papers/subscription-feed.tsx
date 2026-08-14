"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { PaperCard } from "@/components/papers/paper-card";
import { apiClient, publicApiError } from "@/lib/api";

type Feed = components["schemas"]["FeedResponse"];
type Subscription = components["schemas"]["SubscriptionResponse"];

export function SubscriptionFeed({ subscriptionId }: { subscriptionId: string }) {
  const router = useRouter();
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [feed, setFeed] = useState<Feed | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      const api = apiClient();
      const [detail, records] = await Promise.all([
        api.GET("/api/v1/subscriptions/{subscription_id}", {
          params: { path: { subscription_id: subscriptionId } },
          cache: "no-store",
        }),
        api.GET("/api/v1/subscriptions/{subscription_id}/feed", {
          params: { path: { subscription_id: subscriptionId }, query: { limit: 20, offset: 0 } },
          cache: "no-store",
        }),
      ]);
      if (detail.response.status === 401 || records.response.status === 401) {
        router.replace("/login");
        return;
      }
      if (!detail.data || !records.data) {
        throw new Error(publicApiError(detail.error ?? records.error, "无法加载当前期刊记录。"));
      }
      setSubscription(detail.data);
      setFeed(records.data);
    };
    void load().catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "无法加载当前期刊记录。" );
    });
  }, [router, subscriptionId]);

  return (
    <main className="feed-shell" id="main-content">
      <nav className="breadcrumb"><Link href="/subscriptions">← 返回订阅</Link></nav>
      <header className="feed-header">
        <p className="eyebrow">CURRENT JOURNAL RECORDS</p>
        <h1>{subscription?.journal_name ?? "当前期刊记录"}</h1>
        <p className="lede">
          {subscription ? `${subscription.canonical_issn} · Crossref` : "正在加载公开书目元数据…"}
        </p>
        <div className="scope-notice">
          <strong>当前期刊记录</strong>
          <span>非个性化匹配结果 · 非物化日报 · 不含摘要与全文</span>
        </div>
      </header>
      {error ? <div className="error-panel" role="alert"><p>{error}</p></div> : null}
      {!feed && !error ? <p className="status-message">正在加载论文记录…</p> : null}
      {feed?.items.length === 0 ? (
        <div className="empty-state"><strong>暂时没有记录</strong><p>新订阅将在后台轮询完成后显示公开书目数据。</p></div>
      ) : null}
      {feed ? (
        <section className="paper-list" aria-label="论文记录">
          <div className="result-count">共 {feed.total} 条 · 本页 {feed.items.length} 条</div>
          {feed.items.map((paper) => <PaperCard paper={paper} key={paper.id} />)}
        </section>
      ) : null}
    </main>
  );
}
