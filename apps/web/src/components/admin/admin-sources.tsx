"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { AdminLayout, AdminLoading, useAdminGuard } from "@/components/admin/admin-layout";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type Watch = components["schemas"]["AdminSourceWatchResponse"];

export function AdminSources() {
  const ready = useAdminGuard();
  const [items, setItems] = useState<Watch[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const keys = useRef(new Map<string, string>());

  const load = useCallback(async () => {
    const result = await apiClient().GET("/api/v1/admin/source-watches", { cache: "no-store" });
    if (!result.data) throw new Error(publicApiError(result.error, "无法加载来源状态。"));
    setItems(result.data.items);
  }, []);

  useEffect(() => {
    if (!ready) return;
    const timer = window.setTimeout(() => {
      void load().catch((error: unknown) => setMessage(error instanceof Error ? error.message : "无法加载来源状态。"));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load, ready]);

  const mutate = async (watch: Watch) => {
    const action = watch.state === "manual_paused" || watch.state === "automatic_paused" ? "resume" : "pause";
    const actionKey = `${action}:${watch.id}`;
    const idempotencyKey = keys.current.get(actionKey) ?? crypto.randomUUID();
    keys.current.set(actionKey, idempotencyKey);
    setBusy(watch.id);
    setMessage(null);
    try {
      const csrf = await fetchCsrfToken();
      const api = apiClient();
      const result = action === "pause"
        ? await api.POST("/api/v1/admin/source-watches/{watch_id}/pause", { params: { path: { watch_id: watch.id } }, headers: { "x-csrf-token": csrf, "Idempotency-Key": idempotencyKey } })
        : await api.POST("/api/v1/admin/source-watches/{watch_id}/resume", { params: { path: { watch_id: watch.id } }, headers: { "x-csrf-token": csrf, "Idempotency-Key": idempotencyKey } });
      if (!result.data) throw new Error(publicApiError(result.error, "管理命令未完成；再次点击会安全重放同一命令。"));
      keys.current.delete(actionKey);
      setMessage(`命令已记录 · audit #${result.data.audit_event_id}`);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "管理命令未完成；再次点击会安全重放同一命令。");
    } finally {
      setBusy(null);
    }
  };

  if (!ready) return <AdminLoading />;
  return (
    <AdminLayout section="sources">
      <section className="admin-hero">
        <p className="section-kicker">Operations / Source watches</p>
        <h1>来源运行状态</h1>
        <p>人工暂停从下一轮同步生效；已经开始的固定窗口可以安全完成。</p>
      </section>
      {message ? <p className="form-message" role="status">{message}</p> : null}
      <section className="admin-ledger" aria-label="来源 Watch 列表">
        {items.map((watch) => (
          <article className="admin-row" key={watch.id}>
            <div className="admin-row-index">W{watch.id}</div>
            <div>
              <div className="admin-title-line"><h2>{watch.scope_label}</h2><span className={`ops-state ${watch.state}`}>{stateLabel(watch.state)}</span></div>
              <p>{watch.source.toUpperCase()} · {watch.watch_type === "journal" ? "期刊" : "分类"} · 每 {watch.poll_interval_seconds} 秒</p>
              <dl className="admin-facts"><div><dt>下次调度</dt><dd>{formatTime(watch.next_run_at)}</dd></div><div><dt>最近成功</dt><dd>{formatTime(watch.last_success_at)}</dd></div><div><dt>连续错误</dt><dd>{watch.consecutive_errors}</dd></div><div><dt>错误代码</dt><dd>{watch.last_error_code ?? "—"}</dd></div></dl>
            </div>
            {!watch.enabled ? <span className="admin-static-action">用户意图未启用</span> : <button className={watch.state.includes("paused") ? "secondary-button" : "danger-button"} disabled={busy === watch.id} onClick={() => void mutate(watch)} type="button">
              {watch.state.includes("paused") ? "恢复下一轮" : "人工暂停"}
            </button>}
          </article>
        ))}
        {items.length === 0 ? <p className="admin-empty">没有来源 Watch。</p> : null}
      </section>
    </AdminLayout>
  );
}

function stateLabel(state: Watch["state"]) {
  return { active: "运行中", disabled: "未启用", manual_paused: "人工暂停", automatic_paused: "自动冷却" }[state];
}

function formatTime(value: string | null) {
  return value ? new Date(value).toLocaleString("zh-CN") : "—";
}
