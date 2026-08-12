"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type User = components["schemas"]["UserPublic"];
type Subscription = components["schemas"]["SubscriptionResponse"];

export function SubscriptionDashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const api = apiClient();
    const [me, list] = await Promise.all([
      api.GET("/api/v1/auth/me", { cache: "no-store" }),
      api.GET("/api/v1/subscriptions", { cache: "no-store" }),
    ]);
    if (!me.data) {
      router.replace("/login");
      return;
    }
    if (!list.data) {
      throw new Error(publicApiError(list.error, "无法加载订阅，请稍后重试。"));
    }
    setUser(me.data);
    setSubscriptions(list.data.items);
    setLoading(false);
  }, [router]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load().catch(() => {
        setMessage("无法加载订阅，请稍后重试。");
        setLoading(false);
      });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const setEnabled = async (subscription: Subscription, enabled: boolean) => {
    setBusyId(subscription.id);
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().PATCH("/api/v1/subscriptions/{subscription_id}", {
        params: { path: { subscription_id: subscription.id } },
        body: { enabled },
        headers: { "x-csrf-token": csrfToken },
      });
      if (!result.data) {
        throw new Error(publicApiError(result.error, "无法更新订阅。"));
      }
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法更新订阅。");
    } finally {
      setBusyId(null);
    }
  };

  const remove = async (subscription: Subscription) => {
    if (!window.confirm(`删除“${subscription.name}”订阅？已采集的公开书目记录不会立即删除。`)) {
      return;
    }
    setBusyId(subscription.id);
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().DELETE("/api/v1/subscriptions/{subscription_id}", {
        params: { path: { subscription_id: subscription.id } },
        headers: { "x-csrf-token": csrfToken },
      });
      if (!result.response.ok) {
        throw new Error(publicApiError(result.error, "无法删除订阅。"));
      }
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法删除订阅。");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <main className="dashboard-shell" id="main-content">
      <DashboardNav email={user?.email} role={user?.role} />
      <section className="dashboard-intro dashboard-intro-split">
        <div>
          <p className="section-kicker">研究关注 / {subscriptions.length.toString().padStart(2, "0")}</p>
          <h1>期刊与预印本关注列表</h1>
          <p className="lede">期刊订阅保持正式出版脉络；预印本发现帮助你在正式发表前跟进研究动向。</p>
        </div>
        <div className="intro-action">
          <span>不保存摘要、全文或 PDF</span>
          <div className="intro-action-links"><Link className="primary-link large" href="/subscriptions/new">新建期刊订阅</Link><Link className="secondary-link large" href="/subscriptions/preprints/new">发现预印本</Link></div>
        </div>
      </section>

      {message ? <p className="form-message dashboard-message" role="status">{message}</p> : null}

      <section className="subscription-section" aria-labelledby="subscriptions-heading">
        <div className="section-heading rule-heading">
          <div>
            <p className="section-kicker">Watching</p>
            <h2 id="subscriptions-heading">已保存订阅</h2>
          </div>
          <Link className="text-link" href="/feeds">查看今日日报 →</Link>
        </div>
        {loading ? <SubscriptionSkeleton /> : null}
        {!loading && subscriptions.length === 0 ? (
          <div className="empty-state editorial-empty">
            <span aria-hidden="true">01</span>
            <strong>从期刊或研究分类开始</strong>
            <p>确认期刊，或者选择预印本研究分类；数据源会在后台自动协作。</p>
            <div className="hero-actions"><Link className="primary-link" href="/subscriptions/new">建立期刊订阅</Link><Link className="secondary-link" href="/subscriptions/preprints/new">发现预印本</Link></div>
          </div>
        ) : null}
        {!loading && subscriptions.length > 0 ? (
          <div className="subscription-ledger">
            {subscriptions.map((subscription, index) => {
              const includes = subscription.filters.filter((filter) => filter.filter_type === "include_keyword");
              const excludes = subscription.filters.filter((filter) => filter.filter_type === "exclude_keyword");
              const waiting = subscription.configuration_status === "needs_filters";
              return (
                <article className="subscription-row" key={subscription.id}>
                  <span className="ledger-index">{String(index + 1).padStart(2, "0")}</span>
                  <div className="subscription-copy">
                    <div className="subscription-title-line">
                      <h3>{subscription.name}</h3>
                      <span className={`status-label ${subscription.enabled && !waiting ? "active" : ""}`}>
                        {waiting ? "待配置领域" : subscription.enabled ? "日报已启用" : "已暂停"}
                      </span>
                    </div>
                    <p>{subscription.subscription_type === "preprint" ? `预印本发现 · ${subscription.taxonomy_nodes.map((node) => node.source_id).join(" / ")}` : `${subscription.journal_name} · ${subscription.canonical_issn}`}</p>
                    <div className="tag-row" aria-label="订阅筛选条件">
                      {subscription.taxonomy_nodes.map((node) => (
                        <span className="data-tag taxonomy" key={node.id}>{node.display_name}</span>
                      ))}
                      {includes.map((filter) => <span className="data-tag" key={`i-${filter.value}`}>＋ {filter.value}</span>)}
                      {excludes.map((filter) => <span className="data-tag exclusion" key={`e-${filter.value}`}>− {filter.value}</span>)}
                    </div>
                    <p className="subscription-meta">{subscription.timezone} · 每日最多 {subscription.daily_item_limit} 篇 · 规则 v{subscription.filter_version}</p>
                  </div>
                  <div className="row-actions">
                    <Link className="primary-link" href={`/subscriptions/${subscription.id}`}>
                      {waiting ? "完成配置" : "管理"}
                    </Link>
                    {!waiting ? <Link className="secondary-link" href={`/feeds?subscription_id=${subscription.id}`}>日报</Link> : null}
                    <button
                      className="text-button"
                      disabled={busyId === subscription.id}
                      onClick={() => void setEnabled(subscription, !subscription.enabled)}
                      type="button"
                    >
                      {subscription.enabled ? "暂停" : "恢复"}
                    </button>
                    <button
                      className="danger-button"
                      disabled={busyId === subscription.id}
                      onClick={() => void remove(subscription)}
                      type="button"
                    >删除</button>
                  </div>
                </article>
              );
            })}
          </div>
        ) : null}
      </section>
    </main>
  );
}

function SubscriptionSkeleton() {
  return (
    <div className="skeleton-ledger" aria-label="正在加载订阅" role="status">
      {[0, 1].map((item) => <div className="skeleton-row" key={item}><i /><span /><b /></div>)}
    </div>
  );
}
