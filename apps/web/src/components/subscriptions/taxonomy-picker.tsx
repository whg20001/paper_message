"use client";

import { FormEvent, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { apiClient, publicApiError } from "@/lib/api";

type Topic = components["schemas"]["TopicCatalogResponse"];

export function TaxonomyPicker({
  selected,
  onChange,
}: {
  selected: Topic[];
  onChange: (topics: Topic[]) => void;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Topic[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const search = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const result = await apiClient().GET("/api/v1/catalog/topics", {
        params: { query: { q: query, limit: 10 } },
        cache: "no-store",
      });
      if (!result.data) {
        throw new Error(publicApiError(result.error, "领域目录暂时不可用。"));
      }
      setResults(result.data.items);
      if (result.data.items.length === 0) {
        setMessage("没有找到对应领域，请换一个更具体的研究术语。");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "领域目录暂时不可用。");
    } finally {
      setBusy(false);
    }
  };

  const add = (topic: Topic) => {
    if (selected.some((item) => item.topic.id === topic.topic.id)) return;
    if (selected.length >= 10) {
      setMessage("每个订阅最多选择 10 个领域节点。");
      return;
    }
    onChange([...selected, topic]);
  };

  return (
    <section className="taxonomy-picker" aria-labelledby="taxonomy-heading">
      <div className="wizard-section-heading">
        <span>02</span>
        <div><h2 id="taxonomy-heading">选择研究领域</h2><p>使用 Domain → Field → Subfield → Topic 层级。至少选择一个 Topic。</p></div>
      </div>
      <form className="search-form taxonomy-search" onSubmit={search}>
        <label className="sr-only" htmlFor="topic-query">研究领域或主题</label>
        <input
          id="topic-query"
          maxLength={100}
          minLength={2}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="例如 machine learning 或 biodiversity"
          required
          value={query}
        />
        <button className="secondary-button" disabled={busy} type="submit">{busy ? "查询中…" : "查找领域"}</button>
      </form>
      {message ? <p className="inline-note" role="status">{message}</p> : null}
      {results.length > 0 ? (
        <div className="taxonomy-results" aria-label="领域搜索结果">
          {results.map((topic) => {
            const isSelected = selected.some((item) => item.topic.id === topic.topic.id);
            return (
              <button
                aria-pressed={isSelected}
                className={`taxonomy-result ${isSelected ? "selected" : ""}`}
                disabled={isSelected}
                key={topic.topic.id}
                onClick={() => add(topic)}
                type="button"
              >
                <span>{topic.topic.display_name}</span>
                <small>{topic.path_label}</small>
              </button>
            );
          })}
        </div>
      ) : null}
      {selected.length > 0 ? (
        <div className="selected-taxonomy" aria-label="已选择领域">
          <p>已选择 {selected.length} 个 Topic</p>
          {selected.map((topic) => (
            <div key={topic.topic.id}>
              <span><strong>{topic.topic.display_name}</strong><small>{topic.domain.display_name} / {topic.field.display_name} / {topic.subfield.display_name}</small></span>
              <button aria-label={`移除 ${topic.topic.display_name}`} onClick={() => onChange(selected.filter((item) => item.topic.id !== topic.topic.id))} type="button">移除</button>
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
}
