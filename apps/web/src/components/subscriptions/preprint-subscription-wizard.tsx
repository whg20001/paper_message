"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { DashboardNav } from "@/components/dashboard-nav";
import { MatchReason } from "@/components/papers/match-reason";
import { PaperCard } from "@/components/papers/paper-card";
import { ArxivAttribution } from "@/components/sources/arxiv-attribution";
import { ArxivCategoryBrowser } from "@/components/subscriptions/arxiv-category-browser";
import { SelectedArxivCategories } from "@/components/subscriptions/arxiv-category-picker";
import { ArxivTopicRecommendations } from "@/components/subscriptions/arxiv-topic-recommendations";
import {
  type PreprintMatchMode,
  PreprintMatchModeControl,
} from "@/components/subscriptions/preprint-match-mode";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type Category = components["schemas"]["ArxivCategoryResponse"];
type Preview = components["schemas"]["PreprintSubscriptionPreviewResponse"];
type ChipKind = "include" | "exclude";
type AuthStatus = "checking" | "ready" | "error";

export function PreprintSubscriptionWizard() {
  const router = useRouter();
  const handleUnauthorized = useCallback(() => router.replace("/login"), [router]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [includeKeywords, setIncludeKeywords] = useState<string[]>([]);
  const [excludeKeywords, setExcludeKeywords] = useState<string[]>([]);
  const [matchMode, setMatchMode] = useState<PreprintMatchMode>("focused");
  const [timezone, setTimezone] = useState("UTC");
  const [dailyItemLimit, setDailyItemLimit] = useState(20);
  const [name, setName] = useState("预印本发现");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<"preview" | "save" | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatus>("checking");
  const [authError, setAuthError] = useState<string | null>(null);
  const [authAttempt, setAuthAttempt] = useState(0);
  const [userEmail, setUserEmail] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      void apiClient().GET("/api/v1/auth/me", { cache: "no-store" }).then((result) => {
        if (!active) return;
        if (result.response.status === 401) {
          router.replace("/login");
          return;
        }
        if (!result.data) {
          setAuthError(publicApiError(result.error, "无法验证登录状态，请重试。"));
          setAuthStatus("error");
          return;
        }
        setUserEmail(result.data.email);
        setAuthStatus("ready");
      }).catch(() => {
        if (!active) return;
        setAuthError("无法验证登录状态，请重试。");
        setAuthStatus("error");
      });
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [authAttempt, router]);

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

  const categoryCodes = useMemo(() => categories.map((item) => item.code), [categories]);
  const selectedCategoryCodes = useMemo(() => new Set(categoryCodes), [categoryCodes]);
  const modeReady = matchMode === "broad" || includeKeywords.length > 0;
  const formReady = categoryCodes.length > 0 && modeReady;

  const resetPreview = <T,>(setter: (value: T) => void, value: T) => {
    setter(value);
    setPreview(null);
  };

  const applyRecommendation = (suggestedCategories: Category[], suggestedKeywords: string[]) => {
    const merged = mergeRecommendationSelection(
      categories,
      includeKeywords,
      suggestedCategories,
      suggestedKeywords,
    );
    if (merged.error) return merged.error;
    setCategories(merged.categories);
    setIncludeKeywords(merged.keywords);
    if (suggestedKeywords.length > 0) setMatchMode("focused");
    setPreview(null);
    return null;
  };

  const addCategory = (category: Category) => {
    if (selectedCategoryCodes.has(category.code)) return null;
    if (categories.length >= 10) return "最多选择 10 个预印本分类。";
    setCategories([...categories, category]);
    setPreview(null);
    return null;
  };

  const runPreview = useCallback(async (background = false) => {
    if (!formReady) return;
    if (!background) setBusy("preview");
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/subscriptions/preprints/preview", {
        body: {
          category_codes: categoryCodes,
          match_mode: matchMode,
          include_keywords: includeKeywords,
          exclude_keywords: excludeKeywords,
          timezone,
          daily_item_limit: dailyItemLimit,
        },
        headers: { "x-csrf-token": csrfToken },
      });
      if (result.response.status === 401) {
        router.replace("/login");
        return;
      }
      if (!result.data) {
        throw new Error(publicApiError(result.error, "无法生成预印本匹配预览。"));
      }
      setPreview(result.data);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法生成预印本匹配预览。");
    } finally {
      if (!background) setBusy(null);
    }
  }, [
    categoryCodes,
    dailyItemLimit,
    excludeKeywords,
    formReady,
    includeKeywords,
    matchMode,
    router,
    timezone,
  ]);

  useEffect(() => {
    if (
      !preview
      || !["syncing", "partial"].includes(preview.sync_state)
      || preprintSyncCopy(preview).sourceUnavailable
    ) return;
    const delay = Math.max(3, preview.retry_after_seconds ?? 5) * 1000;
    const timer = window.setTimeout(() => void runPreview(true), delay);
    return () => window.clearTimeout(timer);
  }, [preview, runPreview]);

  const save = async () => {
    if (!formReady || !name.trim()) return;
    setBusy("save");
    setMessage(null);
    try {
      const csrfToken = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/subscriptions/preprints", {
        body: {
          name,
          category_codes: categoryCodes,
          match_mode: matchMode,
          include_keywords: includeKeywords,
          exclude_keywords: excludeKeywords,
          timezone,
          daily_item_limit: dailyItemLimit,
        },
        headers: { "x-csrf-token": csrfToken },
      });
      if (result.response.status === 401) {
        router.replace("/login");
        return;
      }
      if (!result.data) {
        throw new Error(publicApiError(result.error, "无法保存预印本发现。"));
      }
      router.push(`/subscriptions/${result.data.id}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法保存预印本发现。");
      setBusy(null);
    }
  };

  if (authStatus !== "ready") {
    return (
      <main className="dashboard-shell wizard-shell preprint-wizard" id="main-content">
        {authStatus === "checking" ? (
          <p className="status-message" role="status">正在验证登录状态…</p>
        ) : (
          <div className="error-panel" role="alert">
            <strong>无法打开预印本发现</strong>
            <p>{authError}</p>
            <button
              onClick={() => {
                setAuthError(null);
                setAuthStatus("checking");
                setAuthAttempt((value) => value + 1);
              }}
              type="button"
            >
              重新验证
            </button>
          </div>
        )}
      </main>
    );
  }

  return (
    <main className="dashboard-shell wizard-shell preprint-wizard" id="main-content">
      <DashboardNav email={userEmail} />
      <nav className="breadcrumb"><Link href="/subscriptions">← 返回关注列表</Link></nav>
      <header className="wizard-hero preprint-hero">
        <p className="section-kicker">New preprint brief</p>
        <h1>先说研究方向，<br />再确认官方分类。</h1>
        <p className="lede">不用记忆 arXiv 分类代码。用自然语言获得可解释建议，再亲自确认分类、标签和匹配方式。</p>
        <ArxivAttribution />
      </header>
      <div className="wizard-layout">
        <div className="wizard-main">
          <ArxivTopicRecommendations
            onAddCategory={addCategory}
            onApply={applyRecommendation}
            onUnauthorized={handleUnauthorized}
            selectedCategoryCodes={selectedCategoryCodes}
          />
          <ArxivCategoryBrowser
            onAdd={addCategory}
            onUnauthorized={handleUnauthorized}
            selectedCodes={selectedCategoryCodes}
          />
          <SelectedArxivCategories
            onChange={(value) => resetPreview(setCategories, value)}
            selected={categories}
          />
          <section className="wizard-block" aria-labelledby="preprint-labels-heading">
            <div className="wizard-section-heading">
              <span>02</span>
              <div><h2 id="preprint-labels-heading">编辑标签规则</h2><p>建议只是起点；标签可以修改，排除规则始终优先。</p></div>
            </div>
            <div className="keyword-columns">
              <KeywordEditor
                kind="include"
                label="包含标签"
                onChange={(value) => resetPreview(setIncludeKeywords, value)}
                values={includeKeywords}
              />
              <KeywordEditor
                kind="exclude"
                label="排除标签"
                onChange={(value) => resetPreview(setExcludeKeywords, value)}
                values={excludeKeywords}
              />
            </div>
          </section>
          <PreprintMatchModeControl
            includeCount={includeKeywords.length}
            onChange={(value) => resetPreview(setMatchMode, value)}
            value={matchMode}
          />
          <section className="wizard-block" aria-labelledby="preprint-delivery-heading">
            <div className="wizard-section-heading">
              <span>04</span>
              <div><h2 id="preprint-delivery-heading">日报边界</h2><p>首次提交日期用于排序；修订时间单独标明，不伪装成正式发表日期。</p></div>
            </div>
            <div className="delivery-fields">
              <label><span>关注名称</span><input maxLength={200} onChange={(event) => setName(event.target.value)} required value={name} /></label>
              <label><span>IANA 时区</span><input maxLength={64} onChange={(event) => resetPreview(setTimezone, event.target.value)} required value={timezone} /></label>
              <label><span>每日篇数</span><select onChange={(event) => resetPreview(setDailyItemLimit, Number(event.target.value))} value={dailyItemLimit}>{[10, 20, 30, 40, 50].map((value) => <option key={value} value={value}>{value} 篇</option>)}</select></label>
            </div>
          </section>
        </div>
        <aside className="wizard-summary" aria-label="预印本发现配置摘要">
          <p className="section-kicker">Preview gate</p>
          <h2>{categories.length > 0 ? `${categories.length} 个官方分类` : "等待确认分类"}</h2>
          <dl>
            <div><dt>分类</dt><dd>{categories.length || "—"}</dd></div>
            <div><dt>包含</dt><dd>{includeKeywords.length}</dd></div>
            <div><dt>排除</dt><dd>{excludeKeywords.length}</dd></div>
            <div><dt>模式</dt><dd>{matchMode === "focused" ? "精准" : "覆盖"}</dd></div>
            <div><dt>上限</dt><dd>{dailyItemLimit}</dd></div>
          </dl>
          <button
            className="primary-button wide"
            disabled={!formReady || busy !== null}
            onClick={() => void runPreview()}
            type="button"
          >
            {busy === "preview" ? "正在匹配…" : preview ? "重新预览" : "预览匹配预印本"}
          </button>
          <small>{modeReady ? "冷数据由共享后台任务补齐；页面不会等待无界扫描。" : "精准筛选需要至少一个包含标签。"}</small>
        </aside>
      </div>
      {message ? <p className="form-message wizard-message" role="alert">{message}</p> : null}
      {preview ? (
        <section className="preview-section" aria-labelledby="preprint-preview-heading">
          <div className="preview-header">
            <div><p className="section-kicker">Matched preprints only</p><h2 id="preprint-preview-heading">最新匹配预印本</h2><p>{preview.candidate_count} 篇候选中匹配 {preview.match_count} 篇</p></div>
            <SyncState preview={preview} />
          </div>
          {preview.items.length === 0 ? (
            <PreprintPreviewEmptyState preview={preview} />
          ) : (
            <div className="preview-papers">
              {preview.items.map((item) => <div className="preview-paper" key={item.paper.id}><MatchReason reasons={item.reasons} score={item.score} /><PaperCard paper={item.paper} /></div>)}
            </div>
          )}
          <div className="preview-save">
            <div><strong>预览符合预期？</strong><p>保存后，预印本会与期刊论文汇入同一份日报。</p></div>
            <button className="primary-button large" disabled={busy !== null || !name.trim()} onClick={() => void save()} type="button">{busy === "save" ? "正在保存…" : "保存预印本发现"}</button>
          </div>
        </section>
      ) : null}
    </main>
  );
}

export function mergeRecommendationSelection(
  currentCategories: Category[],
  currentKeywords: string[],
  suggestedCategories: Category[],
  suggestedKeywords: string[],
): { categories: Category[]; keywords: string[]; error: string | null } {
  const categoryMap = new Map(currentCategories.map((item) => [item.code, item]));
  for (const category of suggestedCategories) categoryMap.set(category.code, category);
  const keywordMap = new Map(
    currentKeywords.map((item) => [item.normalize("NFKC").toLocaleLowerCase(), item]),
  );
  for (const keyword of suggestedKeywords) {
    const normalized = keyword.normalize("NFKC").toLocaleLowerCase();
    if (!keywordMap.has(normalized)) keywordMap.set(normalized, keyword);
  }
  if (categoryMap.size > 10 || keywordMap.size > 20) {
    return {
      categories: currentCategories,
      keywords: currentKeywords,
      error: "应用建议会超过 10 个分类或 20 个包含标签；请先减少当前选择。",
    };
  }
  return { categories: [...categoryMap.values()], keywords: [...keywordMap.values()], error: null };
}

function KeywordEditor({
  kind,
  label,
  values,
  onChange,
}: {
  kind: ChipKind;
  label: string;
  values: string[];
  onChange: (values: string[]) => void;
}) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const value = draft.trim();
    if (
      !value
      || values.length >= 20
      || values.some((item) => item.normalize("NFKC").toLocaleLowerCase() === value.normalize("NFKC").toLocaleLowerCase())
    ) return;
    onChange([...values, value]);
    setDraft("");
  };
  return (
    <div className={`keyword-editor ${kind}`}>
      <label htmlFor={`preprint-${kind}-keyword`}>{label}</label>
      <div className="chip-input">
        <input
          id={`preprint-${kind}-keyword`}
          maxLength={100}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              add();
            }
          }}
          placeholder={kind === "include" ? "例如 motor imagery" : "例如 survey"}
          value={draft}
        />
        <button aria-label={`添加${label}`} onClick={add} type="button">添加</button>
      </div>
      <div className="tag-row">
        {values.map((value) => (
          <button
            className={`data-tag ${kind === "exclude" ? "exclusion" : ""}`}
            key={value}
            onClick={() => onChange(values.filter((item) => item !== value))}
            title="点击移除"
            type="button"
          >
            {kind === "include" ? "＋" : "−"} {value} ×
          </button>
        ))}
      </div>
    </div>
  );
}

export function preprintSyncCopy(preview: Pick<Preview, "is_complete" | "source_states" | "sync_state">) {
  const sourceUnavailable = preview.source_states.some(
    (source) => source.code === "arxiv_configuration",
  );
  if (sourceUnavailable) {
    return {
      sourceUnavailable: true,
      label: "arXiv 同步当前不可用",
      detail: "当前环境未启用或未通过数据源检查",
      emptyTitle: "当前没有可预览的 arXiv 数据",
      emptyDetail: "分类和标签仍可编辑；数据源可用后再生成匹配预览。",
    };
  }
  const labels = {
    syncing: "正在同步",
    partial: "已有部分结果",
    ready: "分类缓存已就绪",
    failed: "同步失败",
  } as const;
  return {
    sourceUnavailable: false,
    label: labels[preview.sync_state],
    detail: preview.is_complete
      ? "所选分类均为新鲜数据"
      : preview.sync_state === "failed"
        ? "同步已停止，请稍后重试"
        : "结果可能继续增加",
    emptyTitle: preview.sync_state === "syncing"
      ? "正在补齐分类记录"
      : preview.sync_state === "failed"
        ? "当前无法生成预览结果"
        : "当前没有符合规则的预印本",
    emptyDetail: preview.sync_state === "syncing"
      ? "页面会自动刷新，无需重复提交。"
      : preview.sync_state === "failed"
        ? "请稍后重试；若持续失败，请检查数据源状态。"
        : "调整分类、标签或匹配方式后重新预览。",
  };
}

function PreprintPreviewEmptyState({ preview }: { preview: Preview }) {
  const copy = preprintSyncCopy(preview);
  return <div className="empty-state"><strong>{copy.emptyTitle}</strong><p>{copy.emptyDetail}</p></div>;
}

function SyncState({ preview }: { preview: Preview }) {
  const copy = preprintSyncCopy(preview);
  return (
    <div className={`sync-state ${preview.sync_state} ${copy.sourceUnavailable ? "source-unavailable" : ""}`} role="status">
      <span aria-hidden="true" />
      <div><strong>{copy.label}</strong><small>{copy.detail}</small></div>
    </div>
  );
}
