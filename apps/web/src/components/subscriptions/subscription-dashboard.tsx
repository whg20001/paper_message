"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { LogoutButton } from "@/components/auth/logout-button";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type User = components["schemas"]["UserPublic"];
type Subscription = components["schemas"]["SubscriptionResponse"];
type CatalogJournal = components["schemas"]["JournalCatalogResponse"];

export function SubscriptionDashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<CatalogJournal[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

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
  }, [router]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load().catch(() => setMessage("无法加载订阅，请稍后重试。"));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const search = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const result = await apiClient().GET("/api/v1/catalog/journals", {
        params: { query: { q: query, platform: "crossref" } },
      });
      if (!result.data) {
        throw new Error(publicApiError(result.error, "期刊查询失败。"));
      }
      setResults(result.data.items);
      if (result.data.items.length === 0) {
        setMessage("未找到带有效 ISSN 的期刊。请尝试完整刊名或 ISSN。" );
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "期刊查询失败。" );
    } finally {
      setBusy(false);
    }
  };

  const subscribe = async (journal: CatalogJournal) => {
    setBusy(true);
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/subscriptions", {
        body: {
          name: journal.title,
          source_platform: "crossref",
          journal_issn: journal.canonical_issn,
        },
        headers: { "x-csrf-token": csrfToken },
      });
      if (!result.data) {
        throw new Error(publicApiError(result.error, "无法创建订阅。"));
      }
      setMessage(`已订阅 ${result.data.journal_name}`);
      setResults([]);
      setQuery("");
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法创建订阅。" );
    } finally {
      setBusy(false);
    }
  };

  const setEnabled = async (subscription: Subscription, enabled: boolean) => {
    setBusy(true);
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
      setMessage(error instanceof Error ? error.message : "无法更新订阅。" );
    } finally {
      setBusy(false);
    }
  };

  const remove = async (subscription: Subscription) => {
    if (!window.confirm(`删除“${subscription.name}”订阅？已采集的公开书目记录不会立即删除。`)) {
      return;
    }
    setBusy(true);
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
      setMessage(error instanceof Error ? error.message : "无法删除订阅。" );
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="dashboard-shell">
      <header className="dashboard-header">
        <div>
          <Link className="brand-link" href="/">PAPER DAILY</Link>
          <p>{user ? user.email : "正在验证会话…"}</p>
        </div>
        <LogoutButton />
      </header>

      <section className="dashboard-intro">
        <p className="eyebrow">CROSSREF · PHASE 01</p>
        <h1>你的期刊观察列表</h1>
        <p className="lede">按刊名或 ISSN 添加期刊。系统只整理公开书目字段与 DOI 官方链接。</p>
      </section>

      <section className="catalog-panel" aria-labelledby="catalog-heading">
        <div>
          <p className="eyebrow">ADD JOURNAL</p>
          <h2 id="catalog-heading">查找 Crossref 期刊</h2>
        </div>
        <form className="search-form" onSubmit={search}>
          <label className="sr-only" htmlFor="journal-query">期刊名称或 ISSN</label>
          <input
            id="journal-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            minLength={2}
            maxLength={100}
            placeholder="例如 Nature Materials 或 1476-4660"
            required
          />
          <button className="primary-button" type="submit" disabled={busy}>查询</button>
        </form>
        {message ? <p className="form-message" role="status">{message}</p> : null}
        {results.length > 0 ? (
          <div className="catalog-results">
            {results.map((journal) => (
              <article className="catalog-item" key={journal.canonical_issn}>
                <div>
                  <h3>{journal.title}</h3>
                  <p>{journal.publisher ?? "Publisher 未提供"}</p>
                  <div className="tag-row">
                    {journal.issns.map((alias) => (
                      <span className="data-tag" key={alias.issn}>{alias.issn} · {alias.media_type}</span>
                    ))}
                  </div>
                </div>
                <button className="secondary-button" type="button" onClick={() => void subscribe(journal)} disabled={busy}>
                  订阅
                </button>
              </article>
            ))}
          </div>
        ) : null}
      </section>

      <section className="subscription-section" aria-labelledby="subscriptions-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">WATCHING</p>
            <h2 id="subscriptions-heading">当前订阅</h2>
          </div>
          <span className="count-badge">{subscriptions.length}</span>
        </div>
        {subscriptions.length === 0 ? (
          <div className="empty-state"><strong>尚无期刊订阅</strong><p>从上方搜索开始建立你的观察列表。</p></div>
        ) : (
          <div className="subscription-grid">
            {subscriptions.map((subscription) => (
              <article className="subscription-card" key={subscription.id}>
                <div className="card-topline">
                  <span className={subscription.enabled ? "status-pill active" : "status-pill"}>
                    {subscription.enabled ? "采集中" : "已暂停"}
                  </span>
                  <span>Crossref</span>
                </div>
                <h3>{subscription.name}</h3>
                <p>{subscription.journal_name}</p>
                <div className="tag-row">
                  {subscription.issns.map((issn) => <span className="data-tag" key={issn}>{issn}</span>)}
                </div>
                <div className="card-actions">
                  <Link className="primary-link" href={`/subscriptions/${subscription.id}`}>查看记录</Link>
                  <button className="text-button" type="button" disabled={busy} onClick={() => void setEnabled(subscription, !subscription.enabled)}>
                    {subscription.enabled ? "暂停" : "恢复"}
                  </button>
                  <button className="danger-button" type="button" disabled={busy} onClick={() => void remove(subscription)}>删除</button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
