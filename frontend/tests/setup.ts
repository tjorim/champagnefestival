import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";
import { configureAxe, toHaveNoViolations } from "jest-axe";
import { expect } from "vitest";
import type { ReactNode } from "react";
import { afterAll, afterEach, beforeAll, beforeEach, vi } from "vitest";

expect.extend(toHaveNoViolations);

// `findBy*` and `waitFor` give up after 1 s by default, too short on a slow CI runner.
configure({ asyncUtilTimeout: 5000 });

// Suppress non-critical axe rules that don't apply to dark-themed SPAs served
// over HTTPS (color-contrast false positives from happy-dom's CSS support).
configureAxe({
  rules: [{ id: "color-contrast", enabled: false }],
});
import { server } from "@/mocks/server";
import { resetAdminStore } from "@/mocks/handlers/admin";
import { OIDC_USER_STORAGE_KEY } from "@/config/oidc";

// Mock react-oidc-context before anything imports it.
// Tests control auth state via these mocks rather than a real OIDC provider.
vi.mock("react-oidc-context", () => ({
  useAuth: vi.fn().mockReturnValue({
    isAuthenticated: true,
    isLoading: false,
    user: {
      access_token: "mock-access-token",
      profile: { sub: "mock-sub", preferred_username: "mock-user" },
    },
    signinRedirect: vi.fn().mockResolvedValue(undefined),
    signoutRedirect: vi.fn().mockResolvedValue(undefined),
  }),
  AuthProvider: ({ children }: { children: ReactNode }) => children,
  hasAuthParams: vi.fn().mockReturnValue(false),
}));

vi.mock("@/app/providers/AuthContext", () => ({
  useAuth: vi.fn().mockReturnValue({
    isAuthenticated: true,
    isLoading: false,
    isSigningIn: false,
    isSigningOut: false,
    accountLabel: "mock-user",
    roles: ["admin"],
    hasRole: vi.fn((role: string) => role === "admin"),
    getAccessToken: vi.fn().mockReturnValue("mock-access-token"),
    authError: null,
    clearAuthError: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    renewSession: vi.fn().mockResolvedValue(false),
  }),
  AuthProvider: ({ children }: { children: ReactNode }) => children,
}));

// Start the MSW Node server before all tests so the same handlers and seed
// data used by the browser dev worker are also used in Vitest.
beforeAll(() => server.listen({ onUnhandledFrame: "error" }));

beforeEach(() => {
  localStorage.setItem(
    OIDC_USER_STORAGE_KEY,
    JSON.stringify({ access_token: "mock-access-token" }),
  );
});

// After each test:
//  1. Remove any per-test handler overrides added via server.use(…).
//  2. Reset in-memory data stores so mutations don't bleed between tests.
afterEach(() => {
  localStorage.removeItem(OIDC_USER_STORAGE_KEY);
  server.resetHandlers();
  resetAdminStore();
});

afterAll(() => server.close());

// Mock Leaflet's map rendering in the test DOM
vi.mock("leaflet", () => ({
  icon: vi.fn().mockReturnValue({}),
  latLng: vi.fn().mockReturnValue({}),
  map: vi.fn().mockReturnValue({
    setView: vi.fn(),
    removeControl: vi.fn(),
    addControl: vi.fn(),
    addLayer: vi.fn(),
  }),
  marker: vi.fn().mockReturnValue({
    addTo: vi.fn().mockReturnValue({
      bindPopup: vi.fn().mockReturnValue({
        openPopup: vi.fn(),
      }),
    }),
  }),
  tileLayer: vi.fn().mockReturnValue({
    addTo: vi.fn(),
  }),
}));
