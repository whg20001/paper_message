type Reason = Record<string, unknown>;

const labels: Record<string, string> = {
  title_phrase: "标题短语",
  title_token: "标题词",
  source_keyword: "来源标签",
  taxonomy: "领域层级",
  arxiv_category: "预印本分类",
};

export function MatchReason({ reasons, score }: { reasons: Reason[]; score: number }) {
  return (
    <div className="match-reasons" aria-label={`匹配分数 ${score}`}>
      <span className="score-stamp"><strong>{score}</strong><small>match</small></span>
      <ul>
        {reasons.slice(0, 8).map((reason, index) => {
          const rule = typeof reason.rule === "string" ? reason.rule : "rule";
          const value = typeof reason.value === "string"
            ? reason.value
            : typeof reason.category_code === "string"
              ? `${reason.category_code}${typeof reason.category_name === "string" ? ` · ${reason.category_name}` : ""}`
              : typeof reason.taxonomy_node_id === "number"
                ? `领域节点 ${reason.taxonomy_node_id}`
                : "已命中";
          const points = typeof reason.score === "number" ? ` +${reason.score}` : "";
          return <li key={`${rule}-${value}-${index}`}><span>{labels[rule] ?? "匹配规则"}</span>{value}{points}</li>;
        })}
      </ul>
    </div>
  );
}
