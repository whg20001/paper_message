import type { components } from "@paper-daily/api-client";

type Status = components["schemas"]["MaterializedFeedResponse"]["status"];

const copy: Record<Status, { title: string; detail: string }> = {
  building: { title: "正在编排今日记录", detail: "匹配结果正在物化，页面会自动刷新。" },
  partial: { title: "部分日报已就绪", detail: "可先阅读当前结果，其余订阅仍在生成。" },
  ready: { title: "日报已就绪", detail: "内容来自当前筛选版本的固定快照。" },
  failed: { title: "日报生成失败", detail: "当前快照未能完成，请稍后重试。" },
};

export function FeedStatus({ status }: { status: Status }) {
  return <div className={`feed-status ${status}`} role="status"><span aria-hidden="true" /><div><strong>{copy[status].title}</strong><small>{copy[status].detail}</small></div></div>;
}
