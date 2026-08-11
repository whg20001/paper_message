"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { FeedHistory } from "@/components/feeds/feed-history";
import { FeedStatus } from "@/components/feeds/feed-status";
import { MatchReason } from "@/components/papers/match-reason";
import { PaperCard } from "@/components/papers/paper-card";
import { apiClient, publicApiError } from "@/lib/api";

type Feed = components["schemas"]["MaterializedFeedResponse"];
type Subscription = components["schemas"]["SubscriptionResponse"];

export function DailyFeed({ feedDate, subscriptionId }: { feedDate?: string | undefined; subscriptionId?: string | undefined }) {
  const router = useRouter();
  const [feed, setFeed] = useState<Feed | null>(null);
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const api = apiClient();
    const feedPromise = feedDate
      ? api.GET("/api/v1/feeds/{feed_date}", { params: { path: { feed_date: feedDate }, query: { subscription_id: subscriptionId ?? null } }, cache: "no-store" })
      : api.GET("/api/v1/feeds/latest", { params: { query: { subscription_id: subscriptionId ?? null } }, cache: "no-store" });
    const [result, list] = await Promise.all([feedPromise, api.GET("/api/v1/subscriptions", { cache: "no-store" })]);
    if (result.response.status === 401 || list.response.status === 401) {
      router.replace("/login");
      return;
    }
    if (feedDate && result.response.status === 404) {
      setError("该日期没有已物化的日报快照。历史不会使用新规则重新生成。");
      setLoading(false);
      return;
    }
    if (!result.data || !list.data) throw new Error(publicApiError(result.error ?? list.error, "无法加载日报。"));
    setFeed(result.data);
    setSubscriptions(list.data.items);
    setError(null);
    setLoading(false);
  }, [feedDate, router, subscriptionId]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load().catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "无法加载日报。");
        setLoading(false);
      });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  useEffect(() => {
    if (feedDate || !feed || !["building", "partial"].includes(feed.status)) return;
    const delay = Math.max(3, feed.retry_after_seconds ?? 5) * 1000;
    const timer = window.setTimeout(() => void load(), delay);
    return () => window.clearTimeout(timer);
  }, [feed, feedDate, load]);

  const activeSubscription = subscriptions.find((item) => item.id === subscriptionId);
  const displayDate = feedDate ?? feed?.feed_dates.at(-1) ?? "今日";

  return (
    <main className="dashboard-shell feed-dashboard" id="main-content">
      <DashboardNav />
      <header className="daily-feed-header">
        <div><p className="section-kicker">Daily brief / {displayDate}</p><h1>{activeSubscription ? activeSubscription.name : feedDate ? "历史日报" : "今日日报"}</h1><p className="lede">按规则分数排序的公开书目快照。相同论文跨订阅只出现一次。</p></div>
        {feed ? <FeedStatus status={feed.status} /> : null}
      </header>
      <div className="feed-toolbar">
        <label htmlFor="subscription-filter">订阅范围<select id="subscription-filter" onChange={(event) => { const id = event.target.value; router.push(id ? `/feeds?subscription_id=${id}` : "/feeds"); }} value={subscriptionId ?? ""}><option value="">全部订阅</option>{subscriptions.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <FeedHistory currentDate={feedDate} subscriptionId={subscriptionId} />
        {feedDate ? <Link className="text-link" href={subscriptionId ? `/feeds?subscription_id=${subscriptionId}` : "/feeds"}>回到今日 →</Link> : null}
      </div>
      {loading ? <FeedSkeleton /> : null}
      {error ? <div className="error-panel" role="alert"><strong>日报不可用</strong><p>{error}</p><button onClick={() => void load()} type="button">重新加载</button></div> : null}
      {!loading && !error && feed?.items.length === 0 ? <div className="empty-state editorial-empty"><span aria-hidden="true">00</span><strong>{feed.status === "building" ? "日报正在生成" : "今日暂无匹配论文"}</strong><p>{feed.status === "building" ? "当前页面会自动刷新。" : "这不是采集失败；当前规则下没有得分大于 0 的论文。"}</p><Link className="secondary-link" href="/subscriptions">检查订阅规则</Link></div> : null}
      {feed && feed.items.length > 0 ? <section className="daily-paper-list" aria-label="日报论文"><div className="result-count">{feed.items.length} 篇匹配论文 · {feed.feed_dates.join(" / ")}</div>{feed.items.map((item, index) => <article className="daily-paper" key={item.paper.id}><span className="daily-rank">{String(index + 1).padStart(2, "0")}</span><div className="daily-paper-main"><PaperCard paper={item.paper} selectedRevision={item.selected_revision} /><div className="subscription-match-list">{item.matches.map((match) => <section key={match.subscription_id}><p>来自订阅 <Link href={`/subscriptions/${match.subscription_id}`}>{match.subscription_name}</Link></p><MatchReason reasons={match.reasons} score={match.score} /></section>)}</div></div></article>)}</section> : null}
    </main>
  );
}

function FeedSkeleton() {
  return <div className="feed-skeleton" aria-label="正在加载日报" role="status">{[0, 1, 2].map((item) => <div key={item}><i /><span /><span /><b /></div>)}</div>;
}
