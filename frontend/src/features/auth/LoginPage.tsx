import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { useAuth } from "./AuthContext";

export default function LoginPage() {
  const { user, signIn } = useAuth();
  const nav = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/dashboard";
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [show, setShow] = useState(false); const [busy, setBusy] = useState(false); const [error, setError] = useState("");
  if (user) return <Navigate to={from} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try { await signIn(email, password); nav(from, { replace: true }); }
    catch (err: any) { setError(err?.response?.status === 429 ? "Too many failed attempts. Please wait a few minutes and try again." : err?.response?.status === 401 || err?.response?.status === 400 || err?.response?.status === 422 ? "Email or password is incorrect. Check them and try again." : "Could not reach the server. Check that the API is running."); }
    finally { setBusy(false); }
  }
  const input = "h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none focus:border-brand";
  return (
    <div className="grid min-h-screen place-items-center bg-brand-mint p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl bg-white p-8 shadow-sm">
        <p className="mb-6 text-2xl font-bold italic text-brand-sidebar">Sellzy</p>
        <h1 className="text-lg font-bold text-slate-900">Sign in to your seller account</h1>
        <label className="mt-6 block text-xs font-semibold">Email
          <input type="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} className={`${input} mt-1.5 font-normal`} /></label>
        <label className="mt-4 block text-xs font-semibold">Password
          <span className="relative mt-1.5 block">
            <input type={show ? "text" : "password"} required value={password} onChange={(e) => setPassword(e.target.value)} className={`${input} pr-10 font-normal`} />
            <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500">
              {show ? <EyeOff size={16} /> : <Eye size={16} />}</button></span></label>
        {error && <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        <button disabled={busy} className="btn-primary mt-6 h-11 w-full disabled:opacity-60">{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </div>);
}
