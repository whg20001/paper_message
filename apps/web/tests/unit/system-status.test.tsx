import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SystemStatus } from "@/components/system-status";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("SystemStatus", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("renders API and dependency status", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        jsonResponse({ name: "Paper Daily API", version: "0.1.0", environment: "test" }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          status: "ready",
          components: { database: "ready", redis: "ready" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    render(<SystemStatus />);

    expect(screen.getByText(/正在检查/)).toBeInTheDocument();
    expect(await screen.findByText("Paper Daily API 0.1.0")).toBeInTheDocument();
    expect(screen.getAllByText("ready")).toHaveLength(2);
  });

  it("shows a recoverable error", async () => {
    vi.stubGlobal("fetch", vi.fn<typeof fetch>().mockRejectedValue(new Error("offline")));

    render(<SystemStatus />);

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "重新检查" })).toBeEnabled();
  });
});
