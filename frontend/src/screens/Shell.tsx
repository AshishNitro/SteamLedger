import { useState } from "react";
import { Link, Navigate, Outlet, useLocation } from "react-router";
import { useLogout, useMe, useMeta } from "../api/queries";
import type { User } from "../api/types";
import { Dialog } from "../ui/Dialog";
import { Loaded } from "../ui/Loaded";
import ui from "../ui/ui.module.css";
import { LoginForm } from "./Login";
import styles from "./screens.module.css";

export function Shell() {
  const me = useMe();
  const meta = useMeta();
  const logout = useLogout();
  const location = useLocation();
  const [user, setUser] = useState<User | null>(null);
  if (me.data && me.data !== user) setUser(me.data);

  const isLoggedOut = me.data === null;
  if (isLoggedOut && (!user || !logout.isIdle)) return <Navigate to="/login" replace state={{ from: location.pathname }} />;

  return (
    <Loaded query={me} what="your account">
      {() => (
        <>
          <a className={styles.skip} href="#content">
            Skip to content
          </a>
          <header className={styles.topBar}>
            <Link to="/" className={styles.brand}>
              <img src="/icon.svg" alt="" width="24" height="24" />
              {meta.data?.app_name}
            </Link>
            <span className={styles.account}>
              <span>
                {user?.name}, {user?.organization}
              </span>
              <button data-kind="quiet" onClick={() => logout.mutate()} disabled={logout.isPending}>
                Log out
              </button>
            </span>
          </header>
          <div id="content" tabIndex={-1}>
            <Outlet />
          </div>
          {isLoggedOut && user && <LoginAgain user={user} />}
        </>
      )}
    </Loaded>
  );
}

/** Covers the page after the session ended, so that input that is not saved stays in place. */
function LoginAgain({ user }: { user: User }) {
  return (
    <Dialog title="Log in again">
      <div className={ui.form}>
        <p>Your session ended. What you entered on this page is still here. Log in as {user.email} to continue.</p>
        <LoginForm knownEmail={user.email} />
        <a href="/login">Use another account</a>
      </div>
    </Dialog>
  );
}
