import { type FormEvent, useState } from "react";
import { Navigate, useLocation } from "react-router";
import { useLogin, useMe, useMeta } from "../api/queries";
import { Field } from "../ui/Field";
import { Problem } from "../ui/Problem";
import ui from "../ui/ui.module.css";
import styles from "./screens.module.css";

function returnPath(state: unknown): string {
  if (typeof state === "object" && state !== null && "from" in state && typeof state.from === "string") return state.from;
  return "/";
}

export function Login() {
  const me = useMe();
  const meta = useMeta();
  const location = useLocation();

  if (me.data) return <Navigate to={returnPath(location.state)} replace />;

  return (
    <main className={styles.login}>
      <div className={styles.loginBox}>
        <h1>{meta.data?.app_name ?? "Log in"}</h1>
        <p>Find periods when a distillation column used more steam than comparable operation, and check the evidence.</p>
        {meta.error && (
          <Problem title="The server did not answer." error={meta.error} onRetry={() => void meta.refetch()} />
        )}
        <LoginForm />
      </div>
    </main>
  );
}

/** With a known email, the form asks only for the password. */
export function LoginForm({ knownEmail }: { knownEmail?: string }) {
  const meta = useMeta();
  const login = useLogin();
  const [email, setEmail] = useState(knownEmail ?? "");
  const [password, setPassword] = useState("");
  const demo = meta.data?.demo_login;
  const showDemo = demo && (!knownEmail || knownEmail === demo.email);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate({ email, password });
  };

  return (
    <form className={ui.form} onSubmit={submit}>
      {!knownEmail && (
        <Field label="Email">
          {(ids) => (
            <input {...ids} type="email" autoComplete="username" required value={email}
              onChange={(event) => setEmail(event.target.value)} />
          )}
        </Field>
      )}
      <Field label="Password">
        {(ids) => (
          <input {...ids} type="password" autoComplete="current-password" required value={password}
            onChange={(event) => setPassword(event.target.value)} />
        )}
      </Field>
      {login.error && <Problem title="Login failed." error={login.error} />}
      <div className={ui.formEnd}>
        <button type="submit" data-kind="primary" disabled={login.isPending}>
          Log in
        </button>
        {showDemo && (
          <button type="button" onClick={() => login.mutate(demo)} disabled={login.isPending}>
            Use demo account
          </button>
        )}
      </div>
    </form>
  );
}
