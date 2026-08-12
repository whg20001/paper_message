"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { components } from "@paper-daily/api-client";

import { AdminLayout, AdminLoading, useAdminGuard } from "@/components/admin/admin-layout";
import { apiClient, fetchCsrfToken, publicApiError } from "@/lib/api";

type Correction = components["schemas"]["AdminCorrectionResponse"];

export function AdminCorrections() {
  const ready = useAdminGuard();
  const [items, setItems] = useState<Correction[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const keys = useRef(new Map<string, string>());

  const load = useCallback(async () => {
    const result = await apiClient().GET("/api/v1/admin/corrections", { cache: "no-store" });
    if (!result.data) throw new Error(publicApiError(result.error, "无法加载纠错请求。"));
    setItems(result.data.items);
  }, []);

  useEffect(() => {
    if (!ready) return;
    const timer = window.setTimeout(() => {
      void load().catch((error: unknown) => setMessage(error instanceof Error ? error.message : "无法加载纠错请求。"));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load, ready]);

  const resolve = async (item: Correction, status: "accepted" | "rejected") => {
    const action = `${item.id}:${status}`;
    const key = keys.current.get(action) ?? crypto.randomUUID();
    keys.current.set(action, key);
    const note = status === "rejected" ? window.prompt("请输入拒绝说明（不会修改论文元数据）") : null;
    if (status === "rejected" && !note?.trim()) return;
    setBusy(item.id);
    try {
      const csrf = await fetchCsrfToken();
      const result = await apiClient().POST("/api/v1/admin/corrections/{correction_id}/resolve", {
        params: { path: { correction_id: item.id } },
        body: { status, resolution_note: note },
        headers: { "x-csrf-token": csrf, "Idempotency-Key": key },
      });
      if (!result.data) throw new Error(publicApiError(result.error, "纠错状态未更新；再次操作会安全重放。"));
      keys.current.delete(action);
      setMessage(`纠错状态已记录 · audit #${result.data.audit_event_id}`);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "纠错状态未更新；再次操作会安全重放。");
    } finally {
      setBusy(null);
    }
  };

  if (!ready) return <AdminLoading />;
  return (
    <AdminLayout section="corrections">
      <section className="admin-hero"><p className="section-kicker">Review / Bibliographic corrections</p><h1>纠错审核</h1><p>接受或拒绝只改变请求状态；系统不会自动覆盖来源书目事实。</p></section>
      {message ? <p className="form-message" role="status">{message}</p> : null}
      <section className="admin-ledger">
        {items.map((item) => <article className="admin-row correction-admin-row" key={item.id}><div className="admin-row-index">C</div><div><div className="admin-title-line"><h2>{item.paper_title}</h2><span className={`ops-state ${item.status}`}>{item.status}</span></div><p className="correction-field">{item.field_name} → {item.claimed_value}</p><blockquote>{item.reason}</blockquote>{item.resolution_note ? <p className="resolution-note">处理说明：{item.resolution_note}</p> : null}</div><div className="admin-action-stack">{item.status === "pending" ? <><button className="primary-button" disabled={busy === item.id} onClick={() => void resolve(item, "accepted")} type="button">接受请求</button><button className="danger-button" disabled={busy === item.id} onClick={() => void resolve(item, "rejected")} type="button">拒绝请求</button></> : <span className="admin-static-action">已处理</span>}</div></article>)}
        {items.length === 0 ? <p className="admin-empty">没有待处理纠错。</p> : null}
      </section>
    </AdminLayout>
  );
}
