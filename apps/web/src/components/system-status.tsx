"use client";

import { useEffect, useState } from "react";

import { createApiClient } from "@paper-daily/api-client";

type ReadyState = {
  status: "ready";
  name: string;
  version: string;
  environment: string;
  database: string;
  redis: string;
};

type SystemState = { status: "loading" } | { status: "error"; message: string } | ReadyState;

async function fetchSystemStatus(signal?: AbortSignal): Promise<ReadyState> {
  const apiClient = createApiClient(window.location.origin);
  const requestOptions = signal ? { signal } : {};
  const [infoResult, readyResult] = await Promise.all([
    apiClient.GET("/api/v1/system/info", requestOptions),
    apiClient.GET("/health/ready", requestOptions),
  ]);
  if (!infoResult.data || !readyResult.data || readyResult.data.status !== "ready") {
    throw new Error("服务尚未就绪");
  }
  return {
    status: "ready",
    name: infoResult.data.name,
    version: infoResult.data.version,
    environment: infoResult.data.environment,
    database: readyResult.data.components.database,
    redis: readyResult.data.components.redis,
  };
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function SystemStatus() {
  const [state, setState] = useState<SystemState>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    void fetchSystemStatus(controller.signal)
      .then(setState)
      .catch((error: unknown) => {
        if (!isAbortError(error)) {
          setState({ status: "error", message: "无法连接基础服务，请稍后重试。" });
        }
      });
    return () => controller.abort();
  }, []);

  const retry = () => {
    setState({ status: "loading" });
    void fetchSystemStatus()
      .then(setState)
      .catch(() =>
        setState({ status: "error", message: "无法连接基础服务，请稍后重试。" }),
      );
  };

  if (state.status === "loading") {
    return <p className="status-message">正在检查 API、PostgreSQL 与 Redis…</p>;
  }

  if (state.status === "error") {
    return (
      <div className="error-panel" role="alert">
        <p>{state.message}</p>
        <button type="button" onClick={retry}>
          重新检查
        </button>
      </div>
    );
  }

  return (
    <div className="status-grid" aria-live="polite">
      <StatusCard label="API" value={`${state.name} ${state.version}`} />
      <StatusCard label="PostgreSQL" value={state.database} />
      <StatusCard label="Redis" value={state.redis} />
      <StatusCard label="环境" value={state.environment} />
    </div>
  );
}

function StatusCard({ label, value }: { label: string; value: string }) {
  return (
    <article className="status-card">
      <span className="status-dot" aria-hidden="true" />
      <div>
        <p>{label}</p>
        <strong>{value}</strong>
      </div>
    </article>
  );
}
