import axios, { type InternalAxiosRequestConfig } from "axios";

// Defaults match the bundled FastAPI backend, reached on the same origin under /api (in production through the
// Vercel/Netlify /api rewrite, in development through the Vite proxy). Override in frontend/.env only if needed.
export const API_URL = import.meta.env.VITE_API_URL ?? "/api";
export const LOGIN_PATH = import.meta.env.VITE_LOGIN_PATH ?? "/token";
export const REFRESH_PATH = import.meta.env.VITE_REFRESH_PATH ?? "/token/refresh";
export const LOGOUT_PATH = "/logout";
export const ME_PATH = import.meta.env.VITE_ME_PATH ?? "/users/me";

// The access token lives in memory only: never in localStorage/sessionStorage, so a script injected into the page cannot
// read it from storage. Reloading the page gets a new one from the HttpOnly refresh cookie (which JavaScript cannot read).
let accessToken: string | null = null;
export const getAccessToken = () => accessToken;
export const setAccessToken = (t: string | null) => { accessToken = t; };

export const api = axios.create({ baseURL: API_URL, withCredentials: true, timeout: 30_000 });
type Retryable = InternalAxiosRequestConfig & { _retry?: boolean };

api.interceptors.request.use((c) => {
  if (accessToken) c.headers.Authorization = `Bearer ${accessToken}`;
  return c;
});

let refreshing: Promise<string | null> | null = null;
/** Exchanges the refresh cookie for a new access token. Concurrent callers share one request. Resolves null if there is no valid session. */
export function refreshAccess(): Promise<string | null> {
  refreshing ??= axios.post(API_URL + REFRESH_PATH, null, { withCredentials: true, timeout: 15_000 })
    .then((r) => { accessToken = r.data.access as string; return accessToken; })
    .catch(() => { accessToken = null; return null; })
    .finally(() => { refreshing = null; });
  return refreshing;
}

api.interceptors.response.use((r) => r, async (e) => {
  const orig = e.config as Retryable | undefined;
  if (e.response?.status === 401 && orig && !orig._retry && !orig.url?.startsWith(LOGIN_PATH)) {
    orig._retry = true;
    const t = await refreshAccess();
    if (t) { orig.headers.Authorization = `Bearer ${t}`; return api(orig); }
    window.dispatchEvent(new Event("auth:expired"));
  }
  return Promise.reject(e);
});
