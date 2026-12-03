import axios from "axios";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { expect, test, vi } from "vitest";
import App from "@/App";
import ErrorBoundary from "@/components/ErrorBoundary";
import { AuthProvider } from "@/features/auth/AuthContext";

const shell = (path: string) => (
  <QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter></QueryClientProvider>);

test("signed out, every page redirects to the login form", async () => {
  vi.spyOn(axios, "post").mockRejectedValue(new Error("no session"));
  render(shell("/finance/withdraws"));
  expect(await screen.findByText("Sign in to your seller account")).toBeTruthy();
  expect(screen.queryByText("Withdraws")).toBeNull();
});

test("a crash shows the error message instead of a blank page", () => {
  const Boom = () => { throw new Error("kaboom"); };
  const orig = console.error; console.error = () => {};
  render(<ErrorBoundary><Boom /></ErrorBoundary>);
  console.error = orig;
  expect(screen.getByRole("alert").textContent).toContain("kaboom");
});
