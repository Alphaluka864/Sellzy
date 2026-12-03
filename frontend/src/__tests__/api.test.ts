import axios from "axios";
import { afterEach, expect, test, vi } from "vitest";
import { api, getAccessToken, setAccessToken } from "@/lib/api";

const unauthorized = (config: any) => Object.assign(new Error("401"), { config, isAxiosError: true, response: { status: 401, data: {}, headers: {}, statusText: "", config } });
const ok = (config: any) => ({ data: { ok: true }, status: 200, statusText: "OK", headers: {}, config });
afterEach(() => { vi.restoreAllMocks(); setAccessToken(null); });

test("a 401 triggers ONE shared refresh, then both requests are retried with the new token", async () => {
  setAccessToken("old");
  const post = vi.spyOn(axios, "post").mockResolvedValue({ data: { access: "new" } });
  const seen: string[] = [];
  api.defaults.adapter = async (config) => { const a = String(config.headers.Authorization); seen.push(a); if (a === "Bearer old") throw unauthorized(config); return ok(config) as any; };
  const [a, b] = await Promise.all([api.get("/x"), api.get("/y")]);
  expect(a.data.ok && b.data.ok).toBe(true);
  expect(post).toHaveBeenCalledTimes(1);
  expect(seen).toEqual(["Bearer old", "Bearer old", "Bearer new", "Bearer new"]);
  expect(getAccessToken()).toBe("new");
  expect(Object.keys(localStorage)).toEqual([]);   // the token is never written to browser storage
  expect(Object.keys(sessionStorage)).toEqual([]);
});

test("a failed refresh clears the token and announces that the session expired", async () => {
  setAccessToken("old");
  vi.spyOn(axios, "post").mockRejectedValue(new Error("no session"));
  const expired = vi.fn(); window.addEventListener("auth:expired", expired);
  api.defaults.adapter = async (config) => { throw unauthorized(config); };
  await expect(api.get("/x")).rejects.toBeTruthy();
  expect(getAccessToken()).toBeNull();
  expect(expired).toHaveBeenCalledTimes(1);
  window.removeEventListener("auth:expired", expired);
});
