"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { PaperCard } from "@/components/papers/paper-card";
import { TaxonomyPicker } from "@/components/subscriptions/taxonomy-picker";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type Feed = components["schemas"]["FeedResponse"];
type Subscription = components["schemas"]["SubscriptionResponse"];
type Topic = components["schemas"]["TopicCatalogResponse"];
type MatchMode = "broad" | "focused";

export function SubscriptionSettings({ subscriptionId }: { subscriptionId: string }) {
  const router = useRouter();
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [records, setRecords] = useState<Feed | null>(null);
  const [replacementTopics, setReplacementTopics] = useState<Topic[]>([]);
  const [name, setName] = useState("");
  const [includes, setIncludes] = useState("");
  const [excludes, setExcludes] = useState("");
  const [timezone, setTimezone] = useState("UTC");
  const [limit, setLimit] = useState(20);
  const [matchMode, setMatchMode] = useState<MatchMode>("broad");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const api = apiClient();
    const [detail, currentRecords] = await Promise.all([
      api.GET("/api/v1/subscriptions/{subscription_id}", { params: { path: { subscription_id: subscriptionId } }, cache: "no-store" }),
      api.GET("/api/v1/subscriptions/{subscription_id}/records", { params: { path: { subscription_id: subscriptionId }, query: { limit: 20, offset: 0 } }, cache: "no-store" }),
    ]);
    if (detail.response.status === 401 || currentRecords.response.status === 401) {
      router.replace("/login");
      return;
    }
    if (!detail.data || !currentRecords.data) throw new Error(publicApiError(detail.error ?? currentRecords.error, "无法加载订阅。"));
    setSubscription(detail.data);
    setRecords(currentRecords.data);
    setName(detail.data.name);
    setIncludes(detail.data.filters.filter((item) => item.filter_type === "include_keyword").map((item) => item.value).join(", "));
    setExcludes(detail.data.filters.filter((item) => item.filter_type === "exclude_keyword").map((item) => item.value).join(", "));
    setTimezone(detail.data.timezone);
    setLimit(detail.data.daily_item_limit);
    setMatchMode(detail.data.match_mode);
    setLoading(false);
  }, [router, subscriptionId]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load().catch((error: unknown) => {
        setMessage(error instanceof Error ? error.message : "无法加载订阅。");
        setLoading(false);
      });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!subscription) return;
    const taxonomyIds = replacementTopics.length > 0 ? replacementTopics.map((item) => item.topic.id) : subscription.taxonomy_nodes.map((item) => item.id);
    if (taxonomyIds.length === 0) {
      setMessage("请先选择至少一个研究领域。");
      return;
    }
    const includeKeywords = splitKeywords(includes);
    if (subscription.subscription_type === "preprint" && matchMode === "focused" && includeKeywords.length === 0) {
      setMessage("精准筛选至少需要一个包含标签。");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().PATCH("/api/v1/subscriptions/{subscription_id}", {
        params: { path: { subscription_id: subscription.id } },
        body: {
          name,
          include_keywords: includeKeywords,
          exclude_keywords: splitKeywords(excludes),
          ...(subscription.subscription_type === "preprint" ? { match_mode: matchMode } : {}),
          taxonomy_node_ids: taxonomyIds,
          timezone,
          daily_item_limit: limit,
        },
        headers: { "x-csrf-token": csrfToken },
      });
      if (!result.data) throw new Error(publicApiError(result.error, "无法保存设置。"));
      setMessage(`设置已保存，筛选规则版本为 v${result.data.filter_version}。`);
      setReplacementTopics([]);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法保存设置。");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="dashboard-shell" id="main-content">
      <DashboardNav />
      <nav className="breadcrumb"><Link href="/subscriptions">← 返回关注列表</Link></nav>
      {loading ? <div className="detail-skeleton" aria-label="正在加载订阅" role="status"><i /><span /><b /></div> : null}
      {message ? <p className="form-message dashboard-message" role="status">{message}</p> : null}
      {subscription ? (
        <>
          <header className="subscription-detail-header">
            <div><p className="section-kicker">{subscription.subscription_type === "preprint" ? "Preprint discovery" : "Journal subscription"} / v{subscription.filter_version}</p><h1>{subscription.name}</h1><p className="lede">{subscription.subscription_type === "preprint" ? subscription.taxonomy_nodes.map((node) => `${node.source_id} · ${node.display_name}`).join(" / ") : `${subscription.journal_name} · ${subscription.canonical_issn}`}</p></div>
            <div className={`detail-state ${subscription.configuration_status === "ready" ? "ready" : ""}`}><span />{subscription.configuration_status === "ready" ? "已配置领域" : "需要完成领域配置"}</div>
          </header>
          <div className="settings-layout">
            <form className="settings-form" onSubmit={save}>
              <div className="section-heading rule-heading"><div><p className="section-kicker">Rules</p><h2>筛选设置</h2></div><Link className="secondary-link" href={`/feeds?subscription_id=${subscription.id}`}>查看日报</Link></div>
              <div className="settings-fields">
                <label><span>订阅名称</span><input maxLength={120} onChange={(event) => setName(event.target.value)} required value={name} /></label>
                <label><span>包含标签（逗号分隔）</span><input onChange={(event) => setIncludes(event.target.value)} placeholder="machine learning, reproducibility" value={includes} /></label>
                <label><span>排除标签（逗号分隔）</span><input onChange={(event) => setExcludes(event.target.value)} placeholder="editorial, correction" value={excludes} /></label>
                <label><span>IANA 时区</span><input maxLength={64} onChange={(event) => setTimezone(event.target.value)} required value={timezone} /></label>
                <label><span>每日篇数</span><select onChange={(event) => setLimit(Number(event.target.value))} value={limit}>{[10, 20, 30, 40, 50].map((value) => <option key={value} value={value}>{value} 篇</option>)}</select></label>
              </div>
              {subscription.subscription_type === "preprint" ? (
                <fieldset className="settings-match-mode">
                  <legend>预印本匹配方式</legend>
                  <label><input checked={matchMode === "focused"} name="settings-match-mode" onChange={() => setMatchMode("focused")} type="radio" /><span><strong>精准筛选</strong><small>分类 + 至少一个包含标签</small></span></label>
                  <label><input checked={matchMode === "broad"} name="settings-match-mode" onChange={() => setMatchMode("broad")} type="radio" /><span><strong>分类覆盖</strong><small>分类入选，标签用于排序</small></span></label>
                  <p>arXiv 标签通常只匹配标题；系统不读取摘要。</p>
                </fieldset>
              ) : null}
              {subscription.taxonomy_nodes.length > 0 && replacementTopics.length === 0 ? <div className="current-taxonomy"><p>当前领域</p><div className="tag-row">{subscription.taxonomy_nodes.map((node) => <span className="data-tag taxonomy" key={node.id}>{node.display_name}</span>)}</div></div> : null}
              {subscription.subscription_type === "journal" ? <TaxonomyPicker onChange={setReplacementTopics} selected={replacementTopics} /> : <p className="field-hint">预印本研究分类保持为创建时所选范围；标签、时区和每日篇数可随时调整。</p>}
              <button className="primary-button large" disabled={busy} type="submit">{busy ? "正在保存…" : "保存并重新匹配"}</button>
            </form>
            <aside className="settings-aside"><p className="section-kicker">Data boundary</p><h2>{subscription.subscription_type === "preprint" ? "预印本不是正式发表" : "当前记录与日报不同"}</h2><p>{subscription.subscription_type === "preprint" ? "版本更新不会把预印本伪装成期刊论文；正式版本会作为独立记录通过关系连接。" : "下方记录用于核对期刊采集情况，不应用个性化筛选。日报只展示当前规则命中的论文。"}</p><dl><div><dt>本地日期</dt><dd>{subscription.timezone}</dd></div><div><dt>索引状态</dt><dd>{subscription.enabled ? "启用" : "暂停"}</dd></div><div><dt>书目来源</dt><dd>{subscription.source_platforms.length} 个后台索引</dd></div>{subscription.subscription_type === "preprint" ? <div><dt>匹配方式</dt><dd>{subscription.match_mode === "focused" ? "精准筛选" : "分类覆盖"}</dd></div> : null}</dl></aside>
          </div>
          <section className="records-section" aria-labelledby="records-heading">
            <div className="section-heading rule-heading"><div><p className="section-kicker">Diagnostics</p><h2 id="records-heading">当前书目记录</h2></div><span>{records?.total ?? 0} 条</span></div>
            {records?.items.length === 0 ? <div className="empty-state"><strong>后台尚未采集到记录</strong><p>共享任务完成后，公开书目记录会出现在这里。</p></div> : null}
            <div className="paper-list">{records?.items.map((paper) => <PaperCard key={paper.id} paper={paper} />)}</div>
          </section>
        </>
      ) : null}
    </main>
  );
}

function splitKeywords(value: string): string[] {
  return value.split(/[,，\n]/).map((item) => item.trim()).filter(Boolean).slice(0, 20);
}
