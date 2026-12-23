import { useState } from "react";
import { ErrorBox, Field, useAction } from "../components/ui";
import { supabase } from "../supabase";

// Sign in, create an account, or get a password reset email.
export default function SignIn() {
  const [mode, setMode] = useState("sign-in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [notice, setNotice] = useState(null);
  const { busy, error, run } = useAction();

  const submit = (e) => {
    e.preventDefault();
    setNotice(null);
    run(async () => {
      if (mode === "sign-in") {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) throw error;
      } else if (mode === "sign-up") {
        const { data, error } = await supabase.auth.signUp({
          email,
          password,
          options: { emailRedirectTo: window.location.origin },
        });
        if (error) throw error;
        if (!data.session) setNotice("Check your email and click the link to confirm your account, then sign in.");
      } else {
        const { error } = await supabase.auth.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/reset-password`,
        });
        if (error) throw error;
        setNotice("If that email has an account, a link to set a new password is on its way.");
      }
    });
  };

  const titles = { "sign-in": "Sign in", "sign-up": "Create an account", reset: "Reset your password" };
  return (
    <div className="mx-auto max-w-sm space-y-6 px-4 py-12">
      <div>
        <h1 className="text-2xl font-semibold text-teal-800">Dental Invoices</h1>
        <p className="text-sm text-slate-600">Treatment plans, payment plans and UAE VAT invoices.</p>
      </div>
      <form onSubmit={submit} className="card space-y-3">
        <h2 className="font-medium">{titles[mode]}</h2>
        <Field label="Email">
          <input className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        {mode !== "reset" && (
          <Field label={mode === "sign-up" ? "Password (at least 8 characters)" : "Password"}>
            <input
              className="input"
              type="password"
              autoComplete={mode === "sign-up" ? "new-password" : "current-password"}
              minLength={mode === "sign-up" ? 8 : undefined}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
        )}
        <ErrorBox error={error} />
        {notice && <p className="rounded-md bg-teal-50 px-3 py-2 text-sm text-teal-900">{notice}</p>}
        <button className="btn w-full" disabled={busy}>{titles[mode]}</button>
      </form>
      <div className="flex justify-between text-sm">
        {mode === "sign-in" ? (
          <>
            <button className="link" onClick={() => setMode("sign-up")}>Create an account</button>
            <button className="link" onClick={() => setMode("reset")}>Forgot password?</button>
          </>
        ) : (
          <button className="link" onClick={() => setMode("sign-in")}>Back to sign in</button>
        )}
      </div>
      <p className="text-xs text-slate-500">
        Staff: ask your clinic owner to add your email first, then create an account with that same email.
      </p>
    </div>
  );
}

export function SetNewPassword({ onDone }) {
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const { error } = await supabase.auth.updateUser({ password });
      if (error) throw error;
      onDone();
    });
  };
  return (
    <form onSubmit={save} className="card mx-auto mt-12 max-w-sm space-y-3">
      <h2 className="font-medium">Choose a new password</h2>
      <Field label="New password (at least 8 characters)">
        <input className="input" type="password" autoComplete="new-password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      <ErrorBox error={error} />
      <button className="btn w-full" disabled={busy}>Save password</button>
    </form>
  );
}
