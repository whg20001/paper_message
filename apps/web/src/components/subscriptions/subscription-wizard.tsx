"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { MatchReason } from "@/components/papers/match-reason";
import { PaperCard } from "@/components/papers/paper-card";
import { TaxonomyPicker } from "@/components/subscriptions/taxonomy-picker";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type Journal = components["schemas"]["JournalCatalogResponse"];
type Preview = components["schemas"]["SubscriptionPreviewResponse"];
type Topic = components["schemas"]["TopicCatalogResponse"];

type ChipKind = "include" | "exclude";

export function SubscriptionWizard() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [journals, setJournals] = useState<Journal[]>([]);
  const [journal, setJournal] = useState<Journal | null>(null);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [includeKeywords, setIncludeKeywords] = useState<string[]>([]);
  const [excludeKeywords, setExcludeKeywords] = useState<string[]>([]);
  const [timezone, setTimezone] = useState("UTC");
  const [dailyItemLimit, setDailyItemLimit] = useState(20);
  const [name, setName] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<"journal" | "preview" | "save" | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        setTimezone(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
      } catch {
        setTimezone("UTC");
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const taxonomyNodeIds = useMemo(() => topics.map((item) => item.topic.id), [topics]);

  const searchJournals = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy("journal");
    setMessage(null);
    try {
      const result = await apiClient().GET("/api/v1/catalog/journals", {
        params: { query: { q: query } },
        cache: "no-store",
      });
      if (!result.data) throw new Error(publicApiError(result.error, "期刊查询失败。"));
      setJournals(result.data.items);
      if (result.data.items.length === 0) setMessage("未找到带有效 ISSN 的期刊，请尝试完整刊名或 ISSN。");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "期刊查询失败。");
    } finally {
      setBusy(null);
    }
  };

  const selectJournal = (selected: Journal) => {
    setJournal(selected);
    setName(selected.title);
    setJournals([]);
    setPreview(null);
    setMessage(null);
  };

  const runPreview = useCallback(async (background = false) => {
    if (!journal || taxonomyNodeIds.length === 0) return;
    if (!background) setBusy("preview");
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/subscriptions/preview", {
        body: {
          journal_issn: journal.canonical_issn,
          include_keywords: includeKeywords,
          exclude_keywords: excludeKeywords,
          taxonomy_node_ids: taxonomyNodeIds,
          timezone,
          daily_item_limit: dailyItemLimit,
        },
        headers: { "x-csrf-token": csrfToken },
      });
      if (result.response.status === 401) {
        router.replace("/login");
        return;
      }
      if (!result.data) throw new Error(publicApiError(result.error, "无法生成匹配预览。"));
      setPreview(result.data);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法生成匹配预览。");
    } finally {
      if (!background) setBusy(null);
    }
  }, [dailyItemLimit, excludeKeywords, includeKeywords, journal, router, taxonomyNodeIds, timezone]);

  useEffect(() => {
    if (!preview || !["syncing", "partial"].includes(preview.sync_state)) return;
    const delay = Math.max(3, preview.retry_after_seconds ?? 5) * 1000;
    const timer = window.setTimeout(() => void runPreview(true), delay);
    return () => window.clearTimeout(timer);
  }, [preview, runPreview]);

  const save = async () => {
    if (!journal || taxonomyNodeIds.length === 0) return;
    setBusy("save");
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/subscriptions", {
        body: {
          name,
          journal_issn: journal.canonical_issn,
          include_keywords: includeKeywords,
          exclude_keywords: excludeKeywords,
          taxonomy_node_ids: taxonomyNodeIds,
          timezone,
          daily_item_limit: dailyItemLimit,
        },
        headers: { "x-csrf-token": csrfToken },
      });
      if (!result.data) throw new Error(publicApiError(result.error, "无法保存订阅。"));
      router.push(`/subscriptions/${result.data.id}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法保存订阅。");
      setBusy(null);
    }
  };

  const canPreview = journal !== null && topics.length > 0 && busy === null;

  return (
    <main className="dashboard-shell wizard-shell" id="main-content">
      <DashboardNav />
      <nav className="breadcrumb"><Link href="/subscriptions">← 返回期刊订阅</Link></nav>
      <header className="wizard-hero">
        <p className="section-kicker">New journal brief</p>
        <h1>先看匹配结果，<br />再决定是否订阅。</h1>
        <p className="lede">期刊是入口；领域、包含标签和排除标签决定日报里出现什么。后台索引不会成为你的配置选项。</p>
      </header>

      <div className="wizard-layout">
        <div className="wizard-main">
          <section className="wizard-block" aria-labelledby="journal-heading">
            <div className="wizard-section-heading">
              <span>01</span>
              <div><h2 id="journal-heading">确认期刊</h2><p>用完整刊名或 ISSN 减少同名刊物误选。</p></div>
            </div>
            {journal ? (
              <div className="selected-journal">
                <div><strong>{journal.title}</strong><p>{journal.publisher ?? "出版社未提供"}</p><div className="tag-row">{journal.issns.map((item) => <span className="data-tag" key={item.issn}>{item.issn} · {item.media_type}</span>)}</div></div>
                <button className="text-button" onClick={() => { setJournal(null); setPreview(null); }} type="button">更换期刊</button>
              </div>
            ) : (
              <>
                <form className="search-form" onSubmit={searchJournals}>
                  <label className="sr-only" htmlFor="journal-query">期刊名称或 ISSN</label>
                  <input id="journal-query" maxLength={100} minLength={2} onChange={(event) => setQuery(event.target.value)} placeholder="例如 Journal of Open Source Software" required value={query} />
                  <button className="primary-button" disabled={busy === "journal"} type="submit">{busy === "journal" ? "检索中…" : "检索期刊"}</button>
                </form>
                {journals.length > 0 ? <div className="journal-results">{journals.map((item) => <button className="journal-result" key={item.canonical_issn} onClick={() => selectJournal(item)} type="button"><span><strong>{item.title}</strong><small>{item.publisher ?? "出版社未提供"}</small></span><b>{item.canonical_issn}</b></button>)}</div> : null}
              </>
            )}
          </section>

          <TaxonomyPicker onChange={(value) => { setTopics(value); setPreview(null); }} selected={topics} />

          <section className="wizard-block" aria-labelledby="labels-heading">
            <div className="wizard-section-heading">
              <span>03</span>
              <div><h2 id="labels-heading">补充标签规则</h2><p>包含标签增加相关性，排除标签始终优先。可以只使用领域。</p></div>
            </div>
            <div className="keyword-columns">
              <KeywordEditor kind="include" label="包含标签" onChange={(value) => { setIncludeKeywords(value); setPreview(null); }} values={includeKeywords} />
              <KeywordEditor kind="exclude" label="排除标签" onChange={(value) => { setExcludeKeywords(value); setPreview(null); }} values={excludeKeywords} />
            </div>
          </section>

          <section className="wizard-block" aria-labelledby="delivery-heading">
            <div className="wizard-section-heading">
              <span>04</span>
              <div><h2 id="delivery-heading">日报边界</h2><p>日报按 IANA 时区的本地日期物化，不承诺精确发送时间。</p></div>
            </div>
            <div className="delivery-fields">
              <label><span>订阅名称</span><input maxLength={120} onChange={(event) => setName(event.target.value)} required value={name} /></label>
              <label><span>IANA 时区</span><input maxLength={64} onChange={(event) => { setTimezone(event.target.value); setPreview(null); }} placeholder="Asia/Shanghai" required value={timezone} /></label>
              <label><span>每日篇数</span><select onChange={(event) => { setDailyItemLimit(Number(event.target.value)); setPreview(null); }} value={dailyItemLimit}>{[10, 20, 30, 40, 50].map((value) => <option key={value} value={value}>{value} 篇</option>)}</select></label>
            </div>
          </section>
        </div>

        <aside className="wizard-summary" aria-label="订阅配置摘要">
          <p className="section-kicker">Preview gate</p>
          <h2>{journal?.title ?? "等待选择期刊"}</h2>
          <dl><div><dt>领域</dt><dd>{topics.length || "—"}</dd></div><div><dt>包含</dt><dd>{includeKeywords.length}</dd></div><div><dt>排除</dt><dd>{excludeKeywords.length}</dd></div><div><dt>上限</dt><dd>{dailyItemLimit}</dd></div></dl>
          <button className="primary-button wide" disabled={!canPreview} onClick={() => void runPreview(false)} type="button">{busy === "preview" ? "正在匹配…" : preview ? "重新预览" : "预览匹配论文"}</button>
          <small>预览不会保存用户订阅；冷数据会通过共享后台任务补齐。</small>
        </aside>
      </div>

      {message ? <p className="form-message wizard-message" role="alert">{message}</p> : null}
      {preview ? (
        <section className="preview-section" aria-labelledby="preview-heading">
          <div className="preview-header">
            <div><p className="section-kicker">Matched only</p><h2 id="preview-heading">最新匹配论文</h2><p>{preview.candidate_count} 篇候选中匹配 {preview.match_count} 篇</p></div>
            <SyncState preview={preview} />
          </div>
          {preview.items.length === 0 ? <div className="empty-state"><strong>{preview.sync_state === "syncing" ? "正在补齐期刊记录" : "当前没有符合规则的论文"}</strong><p>{preview.sync_state === "syncing" ? "页面会自动刷新，无需重复提交。" : "调整领域或标签后重新预览。"}</p></div> : <div className="preview-papers">{preview.items.map((item) => <div className="preview-paper" key={item.paper.id}><MatchReason reasons={item.reasons} score={item.score} /><PaperCard paper={item.paper} /></div>)}</div>}
          <div className="preview-save"><div><strong>预览符合预期？</strong><p>保存后将按当前规则生成今日与历史日报。</p></div><button className="primary-button large" disabled={busy !== null || name.trim().length === 0} onClick={() => void save()} type="button">{busy === "save" ? "正在保存…" : "保存订阅"}</button></div>
        </section>
      ) : null}
    </main>
  );
}

function KeywordEditor({ kind, label, values, onChange }: { kind: ChipKind; label: string; values: string[]; onChange: (values: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const value = draft.trim();
    if (!value || values.some((item) => item.normalize("NFKC").toLocaleLowerCase() === value.normalize("NFKC").toLocaleLowerCase()) || values.length >= 20) return;
    onChange([...values, value]);
    setDraft("");
  };
  return (
    <div className={`keyword-editor ${kind}`}>
      <label htmlFor={`${kind}-keyword`}>{label}</label>
      <div className="chip-input"><input id={`${kind}-keyword`} maxLength={100} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); add(); } }} placeholder={kind === "include" ? "例如 reproducibility" : "例如 editorial"} value={draft} /><button aria-label={`添加${label}`} onClick={add} type="button">添加</button></div>
      <div className="tag-row">{values.map((value) => <button className={`data-tag ${kind === "exclude" ? "exclusion" : ""}`} key={value} onClick={() => onChange(values.filter((item) => item !== value))} title="点击移除" type="button">{kind === "include" ? "＋" : "−"} {value} ×</button>)}</div>
    </div>
  );
}

function SyncState({ preview }: { preview: Preview }) {
  const labels = { syncing: "正在同步", partial: "已有部分结果", ready: "缓存已就绪", failed: "同步失败" } as const;
  return <div className={`sync-state ${preview.sync_state}`} role="status"><span aria-hidden="true" /><div><strong>{labels[preview.sync_state]}</strong><small>{preview.is_complete ? "两个书目索引均为新鲜数据" : "结果可能继续增加"}</small></div></div>;
}
