"use client";

export type PreprintMatchMode = "broad" | "focused";

export function PreprintMatchModeControl({
  value,
  includeCount,
  onChange,
}: {
  value: PreprintMatchMode;
  includeCount: number;
  onChange: (value: PreprintMatchMode) => void;
}) {
  return (
    <section className="wizard-block match-mode-block" aria-labelledby="preprint-match-mode-heading">
      <div className="wizard-section-heading">
        <span>03</span>
        <div>
          <h2 id="preprint-match-mode-heading">选择匹配方式</h2>
          <p>预印本标签通常只匹配标题；系统不会读取或搜索摘要。</p>
        </div>
      </div>
      <fieldset className="match-mode-options">
        <legend className="sr-only">预印本匹配方式</legend>
        <label className={value === "focused" ? "selected" : ""}>
          <input
            checked={value === "focused"}
            name="preprint-match-mode"
            onChange={() => onChange("focused")}
            type="radio"
          />
          <span><strong>精准筛选</strong><small>必须同时命中所选分类和至少一个包含标签</small></span>
        </label>
        <label className={value === "broad" ? "selected" : ""}>
          <input
            checked={value === "broad"}
            name="preprint-match-mode"
            onChange={() => onChange("broad")}
            type="radio"
          />
          <span><strong>分类覆盖</strong><small>所选分类即可入选，包含标签只用于增加排序分数</small></span>
        </label>
      </fieldset>
      {value === "focused" && includeCount === 0 ? (
        <p className="form-message" role="alert">精准筛选至少需要一个包含标签；可应用主题建议，或手动添加完整英文短语。</p>
      ) : null}
    </section>
  );
}
