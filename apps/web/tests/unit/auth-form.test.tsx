import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthForm } from "@/components/auth/auth-form";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, refresh }),
}));

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("AuthForm", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("obtains CSRF before registration and shows the generic response", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ csrf_token: "csrf-value" }))
      .mockResolvedValueOnce(
        jsonResponse(
          { message: "If the address is eligible, the account is ready. Please sign in." },
          202,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);
    render(<AuthForm mode="register" />);

    fireEvent.change(screen.getByLabelText("邮箱"), { target: { value: "user@example.com" } });
    fireEvent.change(screen.getByLabelText("密码"), {
      target: { value: "A sufficiently long passphrase 42!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "创建账户" }));

    expect(await screen.findByText("账户已处理，请登录继续。")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const request = fetchMock.mock.calls[1]?.[0];
    const options = fetchMock.mock.calls[1]?.[1];
    const headers = request instanceof Request ? request.headers : new Headers(options?.headers);
    expect(headers.get("x-csrf-token")).toBe("csrf-value");
  });
});
