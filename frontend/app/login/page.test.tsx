import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import LoginPage from "./page";

const mockReplace = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: jest.fn() }),
}));

const mockFetch = jest.fn();

const SIGNED_OUT = { status: 401, meta: { is_authenticated: false } };
const MFA_PENDING = {
  status: 401,
  data: { flows: [{ id: "mfa_authenticate", is_pending: true }] },
};
const SIGNED_IN = { status: 200, meta: { is_authenticated: true } };

function jsonResponse(status: number, body: unknown) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  });
}

/** Routes the page's requests: the password step asks for a code, and codeStatus decides whether the code passes. */
function mockServer(codeStatus: number) {
  mockFetch.mockImplementation((url: string) => {
    if (url === "/csrf/") return jsonResponse(200, {});
    if (url.endsWith("/auth/session")) return jsonResponse(401, SIGNED_OUT);
    if (url.endsWith("/auth/login")) return jsonResponse(401, MFA_PENDING);
    if (url.endsWith("/auth/2fa/authenticate")) {
      return codeStatus === 200
        ? jsonResponse(200, SIGNED_IN)
        : jsonResponse(codeStatus, { status: codeStatus });
    }
    throw new Error(`Unexpected request to ${url}`);
  });
}

async function signInWithPassword() {
  render(<LoginPage />);
  fireEvent.change(screen.getByLabelText("Email"), {
    target: { value: "player@example.com" },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: "S3cure-pass!x" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign In" }));
  return screen.findByLabelText("Authenticator or recovery code");
}

function lastCodeSent(): string | undefined {
  const call = mockFetch.mock.calls.find(([url]) =>
    String(url).endsWith("/auth/2fa/authenticate"),
  );
  return call ? JSON.parse(call[1].body).code : undefined;
}

beforeEach(() => {
  mockFetch.mockReset();
  mockReplace.mockReset();
  global.fetch = mockFetch as unknown as typeof fetch;
  document.cookie = "csrf_token=test-csrf-token";
});

describe("LoginPage MFA step", () => {
  it("asks for a code instead of signing in when MFA is on", async () => {
    mockServer(200);

    await signInWithPassword();

    expect(screen.getByText("Verify Your Identity")).toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("finishes signing in with a 6-digit authenticator code", async () => {
    mockServer(200);
    const codeInput = await signInWithPassword();

    fireEvent.change(codeInput, { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify Code" }));

    await waitFor(() =>
      expect(mockReplace).toHaveBeenCalledWith("/avatar-selection"),
    );
    expect(lastCodeSent()).toBe("123456");
  });

  it("accepts an 8-digit recovery code", async () => {
    mockServer(200);
    const codeInput = await signInWithPassword();

    fireEvent.change(codeInput, { target: { value: "1234-5678" } });
    expect(codeInput).toHaveValue("12345678");
    fireEvent.click(screen.getByRole("button", { name: "Verify Code" }));

    await waitFor(() =>
      expect(mockReplace).toHaveBeenCalledWith("/avatar-selection"),
    );
    expect(lastCodeSent()).toBe("12345678");
  });

  it("keeps the user signed out and explains when the code is wrong", async () => {
    mockServer(400);
    const codeInput = await signInWithPassword();

    fireEvent.change(codeInput, { target: { value: "000000" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify Code" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The code was not accepted",
    );
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("goes back to the password form", async () => {
    mockServer(200);
    await signInWithPassword();

    fireEvent.click(screen.getByRole("button", { name: "Back to Login" }));

    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });
});
