"use client";

import { useEffect, useMemo, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { apiClient, publicApiError } from "@/lib/api";

type Category = components["schemas"]["ArxivCategoryResponse"];

type CategoryGroup = {
  key: string;
  label: string;
  items: Category[];
};

export function ArxivCategoryBrowser({
  selectedCodes,
  onAdd,
  onUnauthorized,
}: {
  selectedCodes: Set<string>;
  onAdd: (category: Category) => string | null;
  onUnauthorized: () => void;
}) {
  const [categories, setCategories] = useState<Category[]>([]);
  const [filter, setFilter] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    void apiClient().GET("/api/v1/catalog/arxiv-categories", {
      params: { query: { q: null, limit: 200 } },
      cache: "no-store",
    }).then((result) => {
      if (!active) return;
      if (result.response.status === 401) {
        onUnauthorized();
        return;
      }
      if (!result.data) {
        setMessage(publicApiError(result.error, "无法加载 arXiv 官方分类。"));
      } else {
        setCategories(result.data.items);
      }
      setLoading(false);
    }).catch((error: unknown) => {
      if (!active) return;
      setMessage(error instanceof Error ? error.message : "无法加载 arXiv 官方分类。");
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [onUnauthorized]);

  const groups = useMemo(() => groupCategories(categories, filter), [categories, filter]);
  return (
    <section className="category-browser" aria-labelledby="official-category-heading">
      <details>
        <summary>
          <span><strong id="official-category-heading">浏览全部 arXiv 官方分类</strong><small>不使用主题建议，按学科组与 archive 手动选择</small></span>
          <b>{categories.length || "—"}</b>
        </summary>
        <div className="category-browser-body">
          <label htmlFor="official-category-filter">筛选官方分类</label>
          <input
            id="official-category-filter"
            maxLength={100}
            onChange={(event) => setFilter(event.target.value)}
            placeholder="输入 cs.HC、Human-Computer Interaction"
            value={filter}
          />
          {loading ? <p role="status">正在加载分类目录…</p> : null}
          {message ? <p className="form-message" role="alert">{message}</p> : null}
          {!loading && groups.length === 0 ? <p role="status">没有匹配的官方分类，请调整筛选词。</p> : null}
          <div className="category-browser-groups">
            {groups.map((group) => (
              <section key={group.key}>
                <header><h3>{group.label}</h3><span>{group.items.length}</span></header>
                <div>
                  {group.items.map((category) => (
                    <button
                      disabled={selectedCodes.has(category.code)}
                      key={category.code}
                      onClick={() => setMessage(onAdd(category))}
                      type="button"
                    >
                      <span><strong>{category.code}</strong><small>{category.display_name}</small></span>
                      <b>{selectedCodes.has(category.code) ? "已选" : "选择"}</b>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>
        </div>
      </details>
    </section>
  );
}

function groupCategories(categories: Category[], query: string): CategoryGroup[] {
  const normalized = query.normalize("NFKC").toLocaleLowerCase().trim();
  const grouped = new Map<string, CategoryGroup>();
  for (const category of categories) {
    const searchable = `${category.code} ${category.display_name} ${category.path_label}`
      .normalize("NFKC")
      .toLocaleLowerCase();
    if (normalized && !searchable.includes(normalized)) continue;
    const archive = category.archive_code ? ` · ${category.archive_code}` : "";
    const key = `${category.group_name}${archive}`;
    const group = grouped.get(key) ?? { key, label: key, items: [] };
    group.items.push(category);
    grouped.set(key, group);
  }
  return [...grouped.values()].sort((left, right) => left.label.localeCompare(right.label));
}
