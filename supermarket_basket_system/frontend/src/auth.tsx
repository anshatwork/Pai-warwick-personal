import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, session, SIGNED_OUT_EVENT } from "./api/client";
import type { Role, SessionOut, User } from "./api/types";

type AuthState =
  | { status: "loading" }
  | { status: "signed-out" }
  | { status: "signed-in"; user: User };

type AuthApi = AuthState & {
  /** Store a session returned by a sign-in route. */
  signIn: (s: SessionOut) => void;
  signOut: () => Promise<void>;
  /** Replace the signed-in user after their account changes. */
  setUser: (user: User) => void;
};

const AuthContext = createContext<AuthApi | null>(null);

const RANK: Record<Role, number> = { customer: 0, staff: 1, manager: 2 };
/** Same ordering as the server (basket_system/auth.py). Only used to choose
 *  what to show: the server checks every request itself. */
export const hasRole = (role: Role, needed: Role) => RANK[role] >= RANK[needed];

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(() => (session.get() ? { status: "loading" } : { status: "signed-out" }));

  useEffect(() => {
    if (state.status !== "loading") return;
    api.me().then(
      (user) => setState({ status: "signed-in", user }),
      () => {
        session.clear();
        setState({ status: "signed-out" });
      },
    );
  }, [state.status]);

  useEffect(() => {
    const onSignedOut = () => setState({ status: "signed-out" });
    window.addEventListener(SIGNED_OUT_EVENT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT_EVENT, onSignedOut);
  }, []);

  const signIn = useCallback((s: SessionOut) => {
    session.set(s.token);
    setState({ status: "signed-in", user: s.user });
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      session.clear();
      setState({ status: "signed-out" });
    }
  }, []);

  const setUser = useCallback((user: User) => setState({ status: "signed-in", user }), []);

  return <AuthContext.Provider value={{ ...state, signIn, signOut, setUser }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthApi {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

/** The signed-in user; only call below a component that has checked status === "signed-in". */
export function useUser(): User {
  const auth = useAuth();
  if (auth.status !== "signed-in") throw new Error("Not signed in");
  return auth.user;
}
