import { FormEvent, ReactNode, useEffect, useRef, useState } from "react";
import { ArrowRight, X } from "lucide-react";
import { api, User } from "./api";
import { Brand } from "./Art";

export function Dialog({
  children,
  close,
  title,
}: {
  children: ReactNode;
  close: () => void;
  title: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <button className="icon close" onClick={close} aria-label="Close">
        <X size={19} />
      </button>
      {children}
    </dialog>
  );
}

export function Account({
  close,
  done,
  invite,
  portfolio,
}: {
  invite: boolean;
  portfolio: boolean;
  close: () => void;
  done: (u: User) => void;
}) {
  const [join, setJoin] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const data = Object.fromEntries(new FormData(e.currentTarget));
    try {
      done(await api<User>("/auth/" + (join ? "register" : "login"), data));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog close={close} title="Account">
      <Brand />
      <h2>{join ? "Create your workspace" : "Welcome back"}</h2>
      <p>
        {portfolio
          ? "Use a new password and non-sensitive files. Questions and matching text go to Azure. Files and chats expire after 24 hours. Your account stays until you delete it."
          : "Sign in to save files and questions on this server."}
      </p>
      <form onSubmit={submit} className="account">
        {join && (
          <label>
            Full name
            <input
              name="full_name"
              autoComplete="name"
              required
              maxLength={100}
            />
          </label>
        )}
        <label>
          Email address
          <input type="email" name="email" autoComplete="email" required />
        </label>
        <label>
          Password
          <input
            type="password"
            name="password"
            minLength={8}
            maxLength={128}
            autoComplete={join ? "new-password" : "current-password"}
            required
            placeholder="At least 8 characters"
          />
        </label>
        {join && invite && (
          <label>
            Registration code
            <input
              type="password"
              name="code"
              required
              maxLength={200}
              autoComplete="off"
            />
          </label>
        )}
        {error && <p className="error">{error}</p>}
        <button className="primary" disabled={busy}>
          {join ? "Create account" : "Sign in"} <ArrowRight size={17} />
        </button>
      </form>
      <button
        className="link"
        disabled={busy}
        onClick={() => {
          setJoin(!join);
          setError("");
        }}
      >
        {join ? "Already registered? Sign in" : "New here? Create an account"}
      </button>
    </Dialog>
  );
}
