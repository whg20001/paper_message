"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { AdminLayout, AdminLoading, useAdminGuard } from "@/components/admin/admin-layout";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type Failure = components["schemas"]["AdminFailureResponse"];

export function AdminFailures() {
  const ready = useAdminGuard();
  const [items, setItems] = useState<Failure[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const keys = useRef(new Map<number, string>());

  const load = useCallback(async () => {
    const result = await apiClient().GET("/api/v1/admin/failures", { cache: "no-store" });
    if (!result.data) throw new Error(publicApiError(result.error, "无法加载失败记录。"));
    setItems(result.data.items);
  }, []);

  useEffect(() => {
    if (!ready) return;
    const timer = window.setTimeout(() => {
      void load().catch((error: unknown) => setMessage(error instanceof Error ? error.message : "无法加载失败记录。"));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load, ready]);

  const retry = async (failure: Failure) => {
    const key = keys.current.get(failure.id) ?? crypto.randomUUID();
    keys.current.set(failure.id, key);
    setBusy(failure.id);
    setMessage(null);
    try {
      const csrf = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/admin/source-run-failures/{failure_id}/retry", {
        params: { path: { failure_id: failure.id } },
        headers: { "x-csrf-token": csrf, "Idempotency-Key": key },
      });
      if (!result.data) throw new Error(publicApiError(result.error, "恢复请求未完成；再次点击会重放同一请求。"));
      keys.current.delete(failure.id);
      setMessage(`恢复意图已持久化 · audit #${result.data.audit_event_id}`);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "恢复请求未完成；再次点击会重放同一请求。");
    } finally {
      setBusy(null);
    }
  };

  if (!ready) return <AdminLoading />;
  return (
    <AdminLayout section="failures">
      <section className="admin-hero"><p className="section-kicker">Diagnostics / Safe failures</p><h1>失败与恢复</h1><p>记录拒绝只用于诊断；来源运行失败才能重新运行未完成的固定窗口。</p></section>
      {message ? <p className="form-message" role="status">{message}</p> : null}
      <section className="admin-ledger" aria-label="失败记录列表">
        {items.map((failure) => (
          <article className="admin-row failure-row" key={`${failure.kind}-${failure.id}`}>
            <div className="admin-row-index">F{failure.id}</div>
            <div>
              <div className="admin-title-line"><h2>{failure.kind === "source_run" ? "来源运行失败" : "记录拒绝"}</h2><span className={`ops-state ${failure.status}`}>{failure.status}</span></div>
              <p>{failure.source.toUpperCase()} · {failure.error_code} · 尝试 {failure.attempt_count} 次</p>
              <small>{new Date(failure.occurred_at).toLocaleString("zh-CN")}{failure.recovery_status ? ` · 恢复 ${failure.recovery_status}` : ""}</small>
            </div>
            {failure.kind === "source_run" && failure.retryable && failure.status !== "resolved" ? <button className="primary-button" disabled={busy === failure.id || failure.recovery_status === "pending" || failure.recovery_status === "dispatched"} onClick={() => void retry(failure)} type="button">请求恢复窗口</button> : <span className="admin-static-action">不可通用重试</span>}
          </article>
        ))}
        {items.length === 0 ? <p className="admin-empty">目前没有失败记录。</p> : null}
      </section>
    </AdminLayout>
  );
}
