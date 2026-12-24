import { useState, useEffect, useRef } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  ChartColumn,
  ChevronDown,
  CircleHelp,
  CirclePlus,
  CornerDownLeft,
  FileSpreadsheet,
  FileText,
  Files,
  Layers3,
  Library,
  LoaderCircle,
  LogOut,
  Menu,
  MessageSquareText,
  Paperclip,
  Plane,
  Plus,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  api,
  ApiError,
  Doc,
  Info,
  prettySize,
  Preview,
  Reply,
  User,
} from "./api";
import { Account, Dialog } from "./Dialogs";
import { Art, Brand } from "./Art";

const modes: Record<string, string> = {
  extract: "Source excerpts",
  ollama: "Ollama RAG",
  azure: "Azure RAG",
};
const examples = [
  {
    name: "People handbook",
    q: "How many days of annual leave do I get?",
    icon: BookOpen,
    style: "purple",
  },
  {
    name: "Quarterly sales",
    q: "What is the total revenue?",
    icon: ChartColumn,
    style: "green",
  },
  {
    name: "Travel policy",
    q: "What is the hotel allowance per night?",
    icon: Plane,
    style: "orange",
  },
];
function Badge({ file }: { file: Doc }) {
  const Icon = file.rows ? FileSpreadsheet : FileText;
  return (
    <span
      className={
        "badge " +
        (file.rows
          ? "green"
          : file.filename.endsWith(".pdf")
            ? "orange"
            : "purple")
      }
    >
      <Icon size={17} />
    </span>
  );
}
export default function App() {
  const [info, setInfo] = useState<Info>();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    async function load() {
      const data = await api<Info>("/health");
      const u = data.public_demo
        ? null
        : await api<User>("/auth/me").catch(() => null);
      if (live) {
        setUser(u);
        setInfo(data);
      }
    }
    load().catch(() =>
      setError("Cannot reach the workspace. Check the server and reload."),
    );
    return () => {
      live = false;
    };
  }, []);
  return info ? (
    <Workspace
      key={user?.id || "demo"}
      info={info}
      user={user}
      change={setUser}
    />
  ) : (
    <main className="loading">
      <Brand />
      {error || "Opening workspace…"}
    </main>
  );
}

function Workspace({
  user,
  info,
  change,
}: {
  user: User | null;
  info: Info;
  change: (u: User | null) => void;
}) {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [filter, setFilter] = useState("");
  const [messages, setMessages] = useState<Reply[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [ready, setReady] = useState(false);
  const [library, setLibrary] = useState(false);
  const [menu, setMenu] = useState(false);
  const [dialog, setDialog] = useState<
    "account" | "info" | "clear" | "deleteAccount" | ""
  >("");
  const [view, setView] = useState<Preview>();
  const [remove, setRemove] = useState<Doc>();
  const [drag, setDrag] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const path = user ? "" : "/demo";
  const [remaining, setRemaining] = useState<number>();
  const [exampleReady, setExampleReady] = useState(false);
  const selected = docs.find((d) => d.id === filter);
  const mode = user ? info.answer_mode : "extract";
  const busy = !!pending || sending;

  function handle(err: unknown) {
    if (err instanceof ApiError && err.status === 401 && user) {
      change(null);
      return;
    }
    setError(err instanceof Error ? err.message : "Something went wrong.");
  }
  async function refreshUsage() {
    if (user && info.portfolio) {
      const usage = await api<{ remaining: number }>("/usage");
      setRemaining(usage.remaining);
    }
  }
  async function tryHandbook() {
    setError("");
    setSending(true);
    try {
      const doc = await api<Doc>("/documents/example", {});
      setDocs((curr) => [doc, ...curr]);
      select(doc.id);
      setQuestion("How often can I work from home?");
      setExampleReady(true);
    } catch (e) {
      handle(e);
    } finally {
      setSending(false);
    }
  }
  async function deleteAccount() {
    try {
      await api("/account", undefined, "DELETE");
      change(null);
    } catch (e) {
      handle(e);
      setDialog("");
    }
  }
  async function sync() {
    const [files, chat] = await Promise.all([
      api<Doc[]>(path + "/documents"),
      user ? api<Reply[]>("/chat/history") : Promise.resolve([]),
    ]);
    setDocs(files);
    setMessages(chat);
    setReady(true);
    void refreshUsage().catch(handle);
  }
  useEffect(() => {
    void sync().catch(handle);
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, pending, library]);
  function select(id: string) {
    setFilter(id);
    setExampleReady(false);
    setLibrary(false);
    setMenu(false);
    setView(undefined);
    setError("");
    setTimeout(() => area.current?.focus(), 50);
  }
  async function ask(input: string) {
    const q = input.trim();
    if (!q || busy || !docs.length) return;
    setError("");
    setPending(q);
    setQuestion("");
    try {
      const reply = await api<Reply>(path + "/chat/ask", {
        question: q,
        document_id: filter || null,
      });
      setMessages((curr) => [...curr, { ...reply, question: q }].slice(-50));
    } catch (e) {
      handle(e);
      setQuestion(q);
    } finally {
      setPending("");
      setExampleReady(false);
      void refreshUsage().catch(handle);
      setTimeout(() => area.current?.focus(), 50);
    }
  }
  function choose() {
    setMenu(false);
    if (info.public_demo) {
      setDialog("info");
      return;
    }
    if (!user) {
      setDialog("account");
      return;
    }
    file.current?.click();
  }
  async function upload(list: FileList | null) {
    if (!list?.length || busy) return;
    if (!user) {
      choose();
      return;
    }
    setSending(true);
    setError("");
    const errors: string[] = [];
    for (const f of Array.from(list)) {
      try {
        if (f.size > info.max_mb * 1024 * 1024)
          throw new Error(`Over ${info.max_mb} MB.`);
        const data = new FormData();
        data.append("file", f);
        const doc = await api<Doc>("/documents/upload", data);
        setDocs((curr) => [doc, ...curr]);
        setFilter(doc.id);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          change(null);
          return;
        }
        errors.push(f.name + " — " + (e as Error).message);
      }
    }
    setError(errors.join(" "));
    setSending(false);
  }
  async function preview(id: string, page = 1) {
    try {
      setView(await api<Preview>(path + "/documents/" + id + "?page=" + page));
    } catch (e) {
      handle(e);
    }
  }
  async function confirmDelete() {
    if (!remove) return;
    try {
      await api("/documents/" + remove.id, undefined, "DELETE");
      if (filter === remove.id) setFilter("");
      await sync();
    } catch (e) {
      handle(e);
    } finally {
      setRemove(undefined);
    }
  }
  async function clearHistory() {
    try {
      if (user) await api("/chat/history", undefined, "DELETE");
      setMessages([]);
    } catch (e) {
      handle(e);
    } finally {
      setDialog("");
    }
  }
  const suggestions = user
    ? selected?.columns.length
      ? selected.columns.slice(0, 3).map((c, i) => ({
          name: selected.filename,
          q: (i === 1 ? "Average " : "Total ") + c,
          icon: ChartColumn,
          style: "green",
        }))
      : []
    : examples.filter(
        (ex) => !selected || selected.filename.startsWith(ex.name),
      );
  const conversation = messages.length > 0 || !!pending;
  const composer = (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        void ask(question);
      }}
    >
      <textarea
        ref={area}
        rows={2}
        aria-label="Ask a question"
        maxLength={1000}
        disabled={!docs.length || busy}
        onChange={(e) => setQuestion(e.target.value)}
        value={question}
        placeholder={
          docs.length
            ? "Ask a question about your documents…"
            : "Add a file to start asking questions"
        }
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void ask(question);
          }
        }}
      />
      <div className="tools">
        {!info.public_demo && (
          <button
            type="button"
            className="icon attach"
            aria-label="Add a document"
            title="Add a document"
            onClick={choose}
            disabled={busy}
          >
            <Paperclip size={18} />
          </button>
        )}
        <label className="scope">
          <Layers3 size={15} />
          <span>{selected?.filename || "All sources"}</span>
          <ChevronDown size={14} />
          <select
            value={filter}
            onChange={(e) => select(e.target.value)}
            aria-label="Choose source"
            disabled={busy}
          >
            <option value="">All sources</option>
            {docs.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename}
              </option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          className="send"
          aria-label="Send question"
          disabled={!question.trim() || !docs.length || busy}
        >
          <ArrowUp size={21} />
        </button>
      </div>
    </form>
  );
  return (
    <div
      className="shell"
      onDragOver={(e) => {
        e.preventDefault();
        if (user && !busy) setDrag(true);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        void upload(e.dataTransfer.files);
      }}
    >
      {drag && (
        <div className="drop" onDragLeave={() => setDrag(false)}>
          Drop files to upload
        </div>
      )}
      <input
        ref={file}
        hidden
        type="file"
        accept=".pdf,.txt,.docx,.csv,.xlsx,.md"
        multiple
        onChange={(e) => {
          void upload(e.target.files);
          e.target.value = "";
        }}
      />
      {menu && (
        <button
          aria-label="Close sidebar"
          className="shade"
          onClick={() => setMenu(false)}
        />
      )}
      <aside className={"side " + (menu ? "open" : "")}>
        <Brand />
        <nav>
          <button
            className={!library ? "active" : ""}
            onClick={() => {
              setLibrary(false);
              setMenu(false);
            }}
          >
            <MessageSquareText size={18} />
            Assistant
          </button>
          <button
            className={library ? "active" : ""}
            onClick={() => {
              setLibrary(true);
              setMenu(false);
            }}
          >
            <Library size={18} />
            Document library<span className="count">{docs.length}</span>
          </button>
        </nav>
        <div className="sourceTitle">
          Sources
          {!info.public_demo && (
            <button
              aria-label="Upload files"
              title="Upload files"
              disabled={busy}
              onClick={choose}
            >
              <Plus size={17} />
            </button>
          )}
        </div>
        <div className="sources">
          <button
            className={!filter ? "current" : ""}
            onClick={() => select("")}
            disabled={busy}
          >
            <Files size={17} />
            All sources
          </button>
          {docs.map((d) => (
            <button
              key={d.id}
              disabled={busy}
              title={d.filename}
              className={filter === d.id ? "current" : ""}
              onClick={() => select(d.id)}
            >
              <Badge file={d} />
              <span>{d.filename}</span>
            </button>
          ))}
          {user && !docs.length && ready && (
            <button onClick={choose} className="emptyAdd">
              <CirclePlus size={16} />
              Upload your first file
            </button>
          )}
        </div>
        <div className="bottom">
          {!user && (
            <div className="guest">
              <span className="pulse" />
              <strong>Sample workspace</strong>
              <p>
                {info.public_demo
                  ? "Explore three sample files. Questions stay in this tab."
                  : "Try the examples or sign in to work with your own files."}
              </p>
              {!info.public_demo && (
                <button onClick={choose}>
                  Sign in or create account <ArrowUpRight size={15} />
                </button>
              )}
            </div>
          )}
          <button
            className="help"
            onClick={() => {
              setDialog("info");
              setMenu(false);
            }}
          >
            <CircleHelp size={17} />
            How it works
          </button>
          {user && (
            <div className="profile">
              <span>{user.full_name[0].toUpperCase()}</span>
              <strong>{user.full_name}</strong>
              <button
                aria-label="Sign out"
                title="Sign out"
                className="icon"
                onClick={async () => {
                  try {
                    await api("/auth/logout", {});
                    change(null);
                  } catch (e) {
                    handle(e);
                  }
                }}
              >
                <LogOut size={17} />
              </button>
            </div>
          )}
        </div>
      </aside>
      <main>
        <header>
          <button
            className="mobile icon"
            onClick={() => setMenu(true)}
            aria-label="Open sidebar"
          >
            <Menu size={20} />
          </button>
          <div className="crumb">
            <span>Workspace</span>
            <i>/</i>
            <strong>{library ? "Document library" : "Assistant"}</strong>
          </div>
          <button
            className="mode"
            title="How it works"
            onClick={() => setDialog("info")}
          >
            <span className="pulse" />
            {modes[mode]}
            {remaining !== undefined && (
              <span
                className="remaining"
                title="AI requests left today. Resets at midnight UTC."
              >
                {" "}
                · {remaining} left
              </span>
            )}
          </button>
          {!user && info.portfolio && (
            <button className="tryAI" onClick={choose}>
              <Sparkles size={15} /> Try Azure AI
            </button>
          )}
          {!library && conversation && (
            <button
              className="icon"
              aria-label="Clear chat"
              title="Clear chat"
              disabled={busy}
              onClick={() => setDialog("clear")}
            >
              <Trash2 size={16} />
            </button>
          )}
        </header>
        {error && (
          <div role="alert" className="error">
            {error}
            <button className="icon" onClick={() => setError("")}>
              <X size={17} />
            </button>
          </div>
        )}
        {sending && <div className="status">Processing files…</div>}
        {library ? (
          <section className="library">
            <div className="listhead">
              <div>
                <h1>Document library</h1>
                <p>
                  {user
                    ? "Review extracted text and manage your files."
                    : "Open a sample to read its contents."}
                </p>
              </div>
              {!info.public_demo && (
                <button className="primary" disabled={busy} onClick={choose}>
                  <Upload size={16} />
                  Add files
                </button>
              )}
            </div>
            {user && (
              <p className="formats">
                PDF, DOCX, TXT, MD, CSV or XLSX · {info.max_mb} MB each ·{" "}
                {info.max_docs} files · First spreadsheet tab only
                {info.portfolio && (
                  <>
                    {" "}
                    · Upload up to 3 files per day. Files and chats expire after
                    24 hours. Use non-sensitive files only.
                  </>
                )}
              </p>
            )}
            {docs.map((d) => (
              <div className="fileRow" key={d.id}>
                <button onClick={() => preview(d.id)}>
                  <Badge file={d} />
                  <span>
                    <strong>{d.filename}</strong>
                    <small>
                      {prettySize(d.size)} · {d.chunks} passages{" "}
                      {d.rows ? " · " + d.rows + " rows" : ""}
                    </small>
                  </span>
                </button>
                <button
                  className="askButton"
                  disabled={busy}
                  onClick={() => select(d.id)}
                >
                  <MessageSquareText size={16} />
                  Ask
                </button>
                {user && (
                  <button
                    aria-label={"Delete " + d.filename}
                    title="Delete document"
                    className="icon"
                    disabled={busy}
                    onClick={() => setRemove(d)}
                  >
                    <Trash2 size={17} />
                  </button>
                )}
              </div>
            ))}
            {!docs.length && ready && (
              <button className="dropzone" onClick={choose}>
                <Upload size={24} />
                Click or drop files here
              </button>
            )}
          </section>
        ) : !conversation ? (
          <section className="welcome">
            <div className="center">
              <Art />
              <h1>
                {user && !docs.length && ready
                  ? "Add your first document"
                  : "What would you like to know?"}
              </h1>
              <p>
                {!user
                  ? "Explore the sample files and see where each answer comes from."
                  : !docs.length
                    ? info.portfolio
                      ? "Try a sample policy or upload a non-sensitive file. Relevant passages and questions go to Azure."
                      : "Drop a file here or choose one from your computer."
                    : mode === "azure"
                      ? "Your question and relevant passages will be sent to Azure."
                      : "Ask across your library or choose one source below."}
              </p>
              {user && !docs.length && ready ? (
                <div className="starter">
                  {info.portfolio && (
                    <button
                      className="primary"
                      disabled={busy}
                      onClick={tryHandbook}
                    >
                      <BookOpen size={17} /> Try the handbook
                    </button>
                  )}
                  <button
                    disabled={busy}
                    className={info.portfolio ? "secondaryFile" : "primary"}
                    onClick={choose}
                  >
                    <Upload size={17} /> Choose files
                  </button>
                </div>
              ) : (
                composer
              )}
              {exampleReady && (
                <small className="hint">
                  Press Enter to ask Azure, or edit the question first.
                </small>
              )}
              {!!suggestions.length && (
                <div className="examples">
                  <div className="kicker">Try a question</div>
                  <div className="cards">
                    {suggestions.map(({ name, q, icon: Icon, style }) => (
                      <button
                        key={q}
                        disabled={!docs.length || busy}
                        onClick={() => ask(q)}
                      >
                        <span className={"badge " + style}>
                          <Icon size={17} />
                        </span>
                        <ArrowUpRight className="diagonal" size={16} />
                        <strong>{q}</strong>
                        <small>{name}</small>
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {user && (
                <small className="hint">
                  {selected?.columns.length
                    ? "Use numeric columns for calculations. Blank cells are skipped."
                    : info.portfolio
                      ? "3 files per day, including the sample · 5 MB each · Files and chats expire after 24 hours"
                      : `PDF, DOCX, TXT, MD, CSV and XLSX · Up to ${info.max_mb} MB each`}
                </small>
              )}
            </div>
          </section>
        ) : (
          <section className="thread">
            <div className="stream">
              <div className="answers" aria-live="polite">
                {messages.map((m, i) => (
                  <article key={i}>
                    <div className="query">{m.question}</div>
                    <div className="response">
                      <div className="label">
                        <Sparkles size={17} /> {m.mode}
                      </div>
                      <div className="text">{m.answer}</div>
                      {m.sources.map((s, j) => (
                        <details key={j}>
                          <summary>
                            <FileText size={15} />
                            <span>
                              [{j + 1}] {s.document} · {s.location}
                            </span>
                            <ChevronDown size={15} />
                          </summary>
                          <p>{s.text}</p>
                          <button
                            className="link"
                            onClick={() => preview(s.document_id)}
                          >
                            Open file text <ArrowUpRight size={14} />
                          </button>
                        </details>
                      ))}
                    </div>
                  </article>
                ))}
                {pending && (
                  <>
                    <div className="query">{pending}</div>
                    <div className="label">
                      <LoaderCircle className="spin" size={18} />
                      Searching selected sources…
                    </div>
                  </>
                )}
                <div ref={end} />
              </div>
            </div>
            <div className="dock">
              {composer}
              <small className="hint">
                {mode === "azure" ? "Relevant text goes to Azure. " : ""}Verify
                answers against the sources. Each question is independent.
              </small>
            </div>
          </section>
        )}
      </main>
      {dialog === "account" && (
        <Account
          invite={info.invite_required}
          portfolio={info.portfolio}
          close={() => setDialog("")}
          done={change}
        />
      )}
      {dialog === "info" && (
        <Dialog title="How it works" close={() => setDialog("")}>
          <Brand />
          <h2>How it works</h2>
          <p>
            Select a file in the sidebar to limit your search. In the library,
            open a filename to review the extracted text.
          </p>
          <p>
            <b>{modes[mode]}</b> ·{" "}
            {mode === "extract"
              ? "The app returns a matching passage verbatim. No language model is called."
              : "A language model answers from retrieved passages. Open citations to check the answer."}
          </p>
          <p>
            For a CSV or XLSX file, try “Total Revenue” or “Average Orders”.
            Calculations use an entire numeric column on the first sheet. Blank
            cells are skipped.
          </p>
          <p>
            {user
              ? "Your last 50 exchanges are saved. Clearing the chat removes them."
              : "These examples use fictional data. Refreshing clears this chat."}{" "}
            {info.public_demo
              ? "The public demo only accepts sample files."
              : user
                ? ""
                : "Sign in to use your own documents."}
          </p>
          {info.portfolio && (
            <p>
              Signed-in users get up to {info.daily_ai_limit} AI requests per
              day, subject to a shared daily limit. Attempts count even if Azure
              times out. Limits reset at midnight UTC. When AI is unavailable
              the app can still show excerpts and calculate totals. Files and
              chats expire after {info.retention_hours} hours. Only upload
              non-sensitive files.
            </p>
          )}
          {info.portfolio && user && (
            <button className="link" onClick={() => setDialog("deleteAccount")}>
              Delete my account and files
            </button>
          )}
        </Dialog>
      )}
      {dialog === "deleteAccount" && (
        <Dialog title="Delete account" close={() => setDialog("")}>
          <h2>Delete your account?</h2>
          <p>This permanently removes your account, files and chat history.</p>
          <div className="actions">
            <button onClick={() => setDialog("")}>Cancel</button>
            <button className="primary danger" onClick={deleteAccount}>
              Delete my account
            </button>
          </div>
        </Dialog>
      )}
      {view && (
        <Dialog title={view.filename} close={() => setView(undefined)}>
          <h2>{view.filename}</h2>
          {view.passages.map((p, i) => (
            <div className="passage" key={i}>
              <b>{p.location}</b>
              <p>{p.text}</p>
            </div>
          ))}
          <div className="actions">
            <button
              disabled={view.page === 1}
              onClick={() => preview(view.id, view.page - 1)}
            >
              Previous
            </button>
            <button
              disabled={view.page * 12 >= view.chunks}
              onClick={() => preview(view.id, view.page + 1)}
            >
              Next
            </button>
            <button className="primary" onClick={() => select(view.id)}>
              Ask this file <CornerDownLeft size={16} />
            </button>
          </div>
        </Dialog>
      )}
      {(remove || dialog === "clear") && (
        <Dialog
          title="Confirm removal"
          close={() => {
            setDialog("");
            setRemove(undefined);
          }}
        >
          <h2>{remove ? "Delete " + remove.filename + "?" : "Clear chat?"}</h2>
          <p>
            {remove
              ? "This removes the file, its index and answers citing it."
              : "This deletes the visible chat history. Your files stay in the library."}
          </p>
          <div className="actions">
            <button
              onClick={() => {
                setDialog("");
                setRemove(undefined);
              }}
            >
              Cancel
            </button>
            <button
              className="primary danger"
              onClick={remove ? confirmDelete : clearHistory}
            >
              {remove ? "Delete file" : "Clear chat"}
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
