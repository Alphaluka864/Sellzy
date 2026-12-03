import { api, ME_PATH, LOGIN_PATH, LOGOUT_PATH, setAccessToken } from "@/lib/api";

export type User = { name: string; role: string };
export async function login(email: string, password: string): Promise<void> {
  // Both keys are sent so the same call works whichever field a backend calls the login name.
  const { data } = await api.post(LOGIN_PATH, { username: email, email, password });
  setAccessToken(data.access);
}
export async function me(): Promise<User> {
  const { data } = await api.get(ME_PATH);
  return { name: data.name, role: data.role };
}
export async function logout(): Promise<void> {
  await api.post(LOGOUT_PATH).catch(() => undefined); // clears the refresh cookie
  setAccessToken(null);
}
export async function changePassword(current: string, next: string): Promise<void> {
  const { data } = await api.post("/users/me/password", { current_password: current, new_password: next });
  setAccessToken(data.access); // other sessions are signed out; this one continues with the new token
}
