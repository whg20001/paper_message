"use client";

import type { components } from "@paper-daily/api-client";

type Category = components["schemas"]["ArxivCategoryResponse"];

export function SelectedArxivCategories({
  selected,
  onChange,
}: {
  selected: Category[];
  onChange: (categories: Category[]) => void;
}) {
  if (selected.length === 0) return null;
  return (
    <div className="selected-categories" aria-live="polite">
      <p>已选官方分类</p>
      <div className="tag-row">
        {selected.map((category) => (
          <button
            className="data-tag taxonomy"
            key={category.code}
            onClick={() => onChange(selected.filter((item) => item.code !== category.code))}
            title="点击移除"
            type="button"
          >
            {category.code} · {category.display_name} ×
          </button>
        ))}
      </div>
    </div>
  );
}
