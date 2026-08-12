import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import PrivacyPage from "@/app/privacy/page";
import SourcesPage from "@/app/sources/page";
import { AdminFailures } from "@/components/admin/admin-failures";
import { CorrectionCenter } from "@/components/corrections/correction-center";

const get = vi.hoisted(() => vi.fn());
const post = vi.hoisted(() => vi.fn());
const replace = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  usePathname: () => "/admin/failures",
  useRouter: () => ({ replace, push: vi.fn(), refresh: vi.fn() }),
}));
vi.mock("@/lib/api", () => ({
  apiClient: () => ({ GET: get, POST: post }),
  fetchCsrfToken: vi.fn().mockResolvedValue("csrf"),
  publicApiError: () => "fixture error",
}));

describe("Phase 04B compliance interfaces", () => {
  afterEach(() => {
    cleanup();
    get.mockReset();
    post.mockReset();
    replace.mockReset();
  });

  it("states current privacy and source boundaries without claiming continuous arXiv live", () => {
    const { rerender } = render(<PrivacyPage />);
    expect(screen.getByText(/不保存原始 IP/)).toBeInTheDocument();
    expect(screen.getByText(/没有自动保留期限/)).toBeInTheDocument();
    rerender(<SourcesPage />);
    expect(screen.getByText(/持续 live 开关保持关闭/)).toBeInTheDocument();
    expect(screen.getByText("Thank you to arXiv for use of its open access interoperability.")).toBeInTheDocument();
  });

  it("renders correction text as inert escaped content", async () => {
    get.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") {
        return { data: { id: "11111111-1111-4111-8111-111111111111", email: "reader@example.test", role: "user", created_at: "2026-08-11T00:00:00Z" } };
      }
      return { data: { total: 1, limit: 20, offset: 0, items: [{ id: "22222222-2222-4222-8222-222222222222", paper_id: 81, paper_title: "Safe title", field_name: "title", claimed_value: "<img src=x onerror=alert(1)>", reason: "<script>alert(1)</script> should remain text", status: "pending", resolution_note: null, resolved_at: null, created_at: "2026-08-11T00:00:00Z", updated_at: "2026-08-11T00:00:00Z" }] } };
    });
    render(<CorrectionCenter initialPaperId={81} />);
    expect(await screen.findByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("script")).toBeNull();
  });

  it("distinguishes record rejection from retryable source-window failure", async () => {
    get.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") {
        return { data: { id: "11111111-1111-4111-8111-111111111111", email: "admin@example.test", role: "admin", created_at: "2026-08-11T00:00:00Z" } };
      }
      return { data: { total: 2, limit: 20, offset: 0, items: [
        { id: 1, kind: "record_rejection", source: "crossref", error_code: "normalization_failed", status: "open", retryable: false, attempt_count: 1, occurred_at: "2026-08-11T00:00:00Z", source_watch_id: 1, recovery_request_id: null, recovery_status: null },
        { id: 2, kind: "source_run", source: "openalex", error_code: "openalex_retryable", status: "open", retryable: true, attempt_count: 5, occurred_at: "2026-08-11T00:00:00Z", source_watch_id: 2, recovery_request_id: null, recovery_status: null },
      ] } };
    });
    render(<AdminFailures />);
    expect(await screen.findByText("记录拒绝")).toBeInTheDocument();
    expect(screen.getByText("来源运行失败")).toBeInTheDocument();
    expect(screen.getByText("不可通用重试")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "请求恢复窗口" })).toBeEnabled());
  });
});
