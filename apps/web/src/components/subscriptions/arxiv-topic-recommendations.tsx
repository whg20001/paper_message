"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { apiClient, publicApiError } from "@/lib/api";

type Category = components["schemas"]["ArxivCategoryResponse"];
type RecommendedCategory = components["schemas"]["ArxivRecommendedCategoryResponse"];
type Suggestion = components["schemas"]["ArxivTopicSuggestionItemResponse"];
type Response = components["schemas"]["ArxivTopicSuggestionResponse"];

export function ArxivTopicRecommendations({
  selectedCategoryCodes,
  onApply,
  onAddCategory,
  onUnauthorized,
}: {
  selectedCategoryCodes: Set<string>;
  onApply: (categories: Category[], keywords: string[]) => string | null;
  onAddCategory: (category: Category) => string | null;
  onUnauthorized: () => void;
}) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<Response | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const generation = useRef(0);

  const search = useCallback(async (value: string | null) => {
    const requestGeneration = ++generation.current;
    setBusy(true);
    setMessage(null);
    try {
      const response = await apiClient().POST("/api/v1/catalog/arxiv-topic-suggestions", {
        body: { query: value, limit: 10 },
        cache: "no-store",
      });
      if (requestGeneration !== generation.current) return;
      if (response.response.status === 401) {
        onUnauthorized();
        return;
      }
      if (!response.data) {
        throw new Error(publicApiError(response.error, "无法生成研究主题建议。"));
      }
      setResult(response.data);
    } catch (error) {
      if (requestGeneration !== generation.current) return;
      setMessage(error instanceof Error ? error.message : "无法生成研究主题建议。");
    } finally {
      if (requestGeneration === generation.current) setBusy(false);
    }
  }, [onUnauthorized]);

  useEffect(() => {
    const timer = window.setTimeout(() => void search(null), 0);
    return () => {
      window.clearTimeout(timer);
      generation.current += 1;
    };
  }, [search]);

  useEffect(() => {
    const cleaned = query.trim();
    if (cleaned.length < 2) return;
    const timer = window.setTimeout(() => void search(cleaned), 300);
    return () => window.clearTimeout(timer);
  }, [query, search]);

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void search(query.trim() || null);
  };

  const knownBci = result?.items.some((item) => item.topic_id === "brain-computer-interface");
  const noResults = Boolean(
    query.trim() && result && result.items.length === 0 && result.direct_categories.length === 0,
  );

  return (
    <section className="wizard-block topic-intent-block" aria-labelledby="topic-intent-heading">
      <div className="wizard-section-heading">
        <span>01</span>
        <div>
          <h2 id="topic-intent-heading">描述你的研究方向</h2>
          <p>可输入中文、英文或常见缩写；系统只在本地目录中生成可编辑建议。</p>
        </div>
      </div>
      <form className="topic-intent-form" onSubmit={submit}>
        <label htmlFor="arxiv-topic-intent">研究方向</label>
        <div>
          <input
            id="arxiv-topic-intent"
            maxLength={100}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="例如 脑机接口、BCI、motor imagery"
            value={query}
          />
          <button className="primary-button" disabled={busy} type="submit">
            {busy ? "分析中…" : "生成建议"}
          </button>
        </div>
        <small>不会搜索或保存摘要，也不会把研究方向发送给外部 AI 服务。</small>
      </form>
      {message ? <p className="form-message" role="alert">{message}</p> : null}
      {knownBci && query.trim() ? (
        <p className="topic-guidance" role="status">
          BCI 不是 arXiv 官方分类；以下是产品建议，请确认并按需编辑。
        </p>
      ) : null}
      {noResults ? (
        <div className="topic-no-result" role="status">
          <strong>没有直接对应的主题建议。</strong>
          <p>arXiv 使用官方学科分类；你可以浏览相关分类，或改用完整英文研究短语。</p>
        </div>
      ) : null}
      {result && result.items.length > 0 ? (
        <div className="topic-suggestion-list" aria-label="研究主题建议">
          {result.items.map((item) => (
            <TopicSuggestionCard
              item={item}
              key={item.topic_id}
              onApply={(categories, keywords) => {
                const error = onApply(categories, keywords);
                setMessage(error);
                return error;
              }}
            />
          ))}
        </div>
      ) : null}
      {result && result.direct_categories.length > 0 ? (
        <div className="direct-category-results">
          <p>直接匹配的官方分类</p>
          <div className="tag-row">
            {result.direct_categories.map((category) => (
              <button
                className="data-tag taxonomy"
                disabled={selectedCategoryCodes.has(category.code)}
                key={category.code}
                onClick={() => setMessage(onAddCategory(category))}
                type="button"
              >
                {selectedCategoryCodes.has(category.code) ? "已选" : "＋"} {category.code} · {category.display_name}
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}

function TopicSuggestionCard({
  item,
  onApply,
}: {
  item: Suggestion;
  onApply: (categories: Category[], keywords: string[]) => string | null;
}) {
  const [categoryCodes, setCategoryCodes] = useState(() => new Set(item.categories.map((entry) => entry.code)));
  const [keywords, setKeywords] = useState(() => new Set(item.suggested_include_keywords));
  const [applied, setApplied] = useState(false);
  const apply = () => {
    const selectedCategories = item.categories
      .filter((entry) => categoryCodes.has(entry.code))
      .map(toCategory);
    const selectedKeywords = item.suggested_include_keywords.filter((entry) => keywords.has(entry));
    const error = onApply(selectedCategories, selectedKeywords);
    if (!error) setApplied(true);
  };
  return (
    <article className="topic-suggestion-card">
      <header>
        <div className="recommendation-title">
          <span className="recommendation-label">产品建议 · 非官方分类</span>
          <h3>{item.display_name_zh}</h3>
          <p>{item.display_name_en}</p>
        </div>
        <div className="recommendation-score" aria-label={`匹配分数 ${item.score}`}>
          <strong>{item.score}</strong>
          <span>{matchLabel(item.match_kind)}</span>
        </div>
      </header>
      {item.matched_aliases.length > 0 ? <p className="matched-alias">根据“{item.matched_aliases.join(" / ")}”匹配</p> : null}
      {item.warning ? <p className="ambiguity-warning" role="status">{item.warning}</p> : null}
      <div className="topic-suggestion-options">
        <fieldset className="recommendation-categories">
          <legend>建议的 arXiv 官方分类</legend>
          {item.categories.map((entry) => (
            <label key={entry.code}>
              <input
                checked={categoryCodes.has(entry.code)}
                onChange={() => setCategoryCodes(toggle(categoryCodes, entry.code))}
                type="checkbox"
              />
              <span><strong>{entry.code} · {entry.display_name}</strong><small>{entry.reason_zh}</small></span>
            </label>
          ))}
        </fieldset>
        <fieldset className="recommendation-keywords">
          <legend>建议的标题标签</legend>
          <p>精准模式至少保留一个；保存前都可编辑。</p>
          <div className="suggested-keyword-grid">
            {item.suggested_include_keywords.map((keyword) => (
              <label key={keyword}>
                <input
                  checked={keywords.has(keyword)}
                  onChange={() => setKeywords(toggle(keywords, keyword))}
                  type="checkbox"
                />
                <span>{keyword}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      <div className="recommendation-actions">
        <p>{categoryCodes.size} 个分类 · {keywords.size} 个标题标签</p>
        <button
          className="primary-button recommendation-apply"
          disabled={categoryCodes.size === 0 || applied}
          onClick={apply}
          type="button"
        >
          {applied ? "已应用，可继续编辑" : "使用建议"}
        </button>
      </div>
    </article>
  );
}

function toCategory(entry: RecommendedCategory): Category {
  return {
    code: entry.code,
    display_name: entry.display_name,
    group_code: entry.group_code,
    group_name: entry.group_name,
    archive_code: entry.archive_code,
    path_label: entry.path_label,
    active: entry.active,
  };
}

function toggle(values: Set<string>, value: string): Set<string> {
  const next = new Set(values);
  if (next.has(value)) next.delete(value);
  else next.add(value);
  return next;
}

function matchLabel(kind: Suggestion["match_kind"]): string {
  return {
    exact: "精确匹配",
    prefix: "前缀匹配",
    tokens: "词组匹配",
    substring: "相关短语",
    typo: "可能的拼写修正",
    featured: "常用主题",
  }[kind];
}
