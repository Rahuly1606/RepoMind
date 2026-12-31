import { useState, useEffect } from "react";

type Repo = { id: string; sha: string; name: string; branch: string };
type Group = { id: string; name: string; members: string[] };
type Thread = { id: string; revision: number; title: string };
type Turn = { q: string; result: Result; position: number };
type Result = {
  thread_id?: string;
  revision?: number;
  context: string;
  resolved: string;
  match?: "literal" | "semantic";
  claims?: string[];
  answers: { repo: string; text: string }[];
  hits: {
    repo: string;
    id: string;
    path: string;
    start: number;
    end: number;
    text: string;
  }[];
  links: {
    key: string;
    routes: [string, string][];
    kind: string;
    refs: {
      repo: string;
      path: string;
      line: number;
      text: string;
      role: string;
    }[];
  }[];
  truncated: boolean;
};

export default function Workspace({
  api,
  repos,
  active,
}: {
  api: (op: string, data?: object) => Promise<unknown>;
  repos: Repo[];
  active: string;
}) {
  const options = repos
    .filter((r) => r.sha)
    .sort((a, b) => Number(b.id === active) - Number(a.id === active));
  const [ids, select] = useState(options.slice(0, 6).map((r) => r.id));
  const [q, setQ] = useState("");
  const [result, set] = useState<Result | null>(null);
  const [turns, remember] = useState<Turn[]>([]);
  const [threads, setThreads] = useState<Thread[]>([]);
  const [thread, openThread] = useState<Thread>();
  const [explain, generate] = useState(false);
  function reset() {
    openThread(undefined);
    remember([]);
    set(null);
    setQ("");
    warn("");
  }
  const [busy, pending] = useState(false);
  const [error, warn] = useState("");
  const [groups, load] = useState<Group[]>([]);
  const [name, rename] = useState("");
  const [chosen, choose] = useState("");
  const selections = options
    .filter((r) => ids.includes(r.id))
    .map(({ id, sha }) => ({ id, sha }));
  const scope = { workspace_id: chosen, selections };
  useEffect(() => {
    let live = true;
    setThreads([]);
    if (chosen && selections.length)
      api("threads", scope)
        .then((data) => {
          if (live && Array.isArray(data)) setThreads(data);
        })
        .catch((e) => {
          if (live) warn(String(e));
        });
    return () => {
      live = false;
    };
  }, [chosen]);
  async function manage(op: string, id: string, before = 0) {
    const current = threads.find((t) => t.id === id);
    if (!current) {
      reset();
      return;
    }
    const name =
      op === "rename_thread" ? prompt("Conversation name", current.title) : "";
    if (
      name === null ||
      (op === "remove_thread" &&
        !confirm("Delete this conversation and all its turns?"))
    )
      return;
    pending(true);
    warn("");
    try {
      const data = (await api(op, {
        ...scope,
        thread_id: id,
        revision: current.revision,
        before,
        name,
      })) as Thread & { turns: Turn[] };
      if (!data) return;
      if (op === "thread") {
        if (before) {
          if (data.revision !== current.revision)
            throw Error("Conversation changed. Reopen it.");
          remember([...data.turns, ...turns]);
        } else {
          reset();
          openThread({ id, title: data.title, revision: data.revision });
          remember(data.turns);
          set(data.turns.at(-1)?.result || null);
        }
      } else if (op === "remove_thread") reset();
      const items = await api("threads", scope);
      if (Array.isArray(items)) setThreads(items);
    } catch (e) {
      reset();
      warn(String(e));
    } finally {
      pending(false);
    }
  }
  useEffect(() => {
    let live = true;
    api("workspaces")
      .then((items) => {
        if (live && Array.isArray(items)) load(items);
      })
      .catch((e) => {
        if (live) warn(String(e));
      });
    return () => {
      live = false;
    };
  }, []);
  async function changeGroup(remove: boolean) {
    pending(true);
    warn("");
    try {
      const response = (await api(
        remove ? "remove_workspace" : "save_workspace",
        remove
          ? { id: chosen }
          : {
              name,
              selections: options
                .filter((r) => ids.includes(r.id))
                .map(({ id, sha }) => ({ id, sha })),
            },
      )) as { id?: string } | null;
      if (!response) return;
      reset();
      const items = await api("workspaces");
      if (Array.isArray(items)) load(items);
      choose(response.id || "");
      rename("");
    } catch (e) {
      warn(String(e));
    } finally {
      pending(false);
    }
  }
  const label = (id: string) => {
    const r = options.find((x) => x.id === id)!;
    return r.name + " · " + r.branch + " · " + r.sha.slice(0, 8);
  };
  return (
    <section aria-label="Workspace analysis">
      <h3>Ask across repositories</h3>
      <div className="bar">
        <select
          aria-label="Saved workspaces"
          disabled={busy}
          value={chosen}
          onChange={(e) => {
            const group = groups.find((g) => g.id === e.target.value);
            reset();
            choose(e.target.value);
            warn("");
            if (group)
              select(
                group.members.filter((id) => options.some((r) => r.id === id)),
              );
          }}
        >
          <option value="">Custom selection</option>
          {groups.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name} ({g.members.length})
            </option>
          ))}
        </select>
        <input
          aria-label="Workspace name"
          placeholder="Workspace name"
          disabled={busy}
          value={name}
          maxLength={150}
          onChange={(e) => rename(e.target.value)}
        />
        <button
          disabled={busy || !name.trim() || !ids.length}
          onClick={() => changeGroup(false)}
        >
          Save workspace
        </button>
        {chosen && (
          <button
            disabled={busy}
            onClick={() => {
              if (
                confirm(
                  "Remove this saved selection? Repositories will be kept.",
                )
              )
                changeGroup(true);
            }}
          >
            Remove workspace
          </button>
        )}
      </div>
      <p>
        Choose up to six snapshots. Answers use source excerpts and verified
        return expressions.
      </p>
      <div className="scope">
        {options.map((r) => (
          <label key={r.id}>
            <input
              type="checkbox"
              checked={ids.includes(r.id)}
              disabled={busy || (!ids.includes(r.id) && ids.length >= 6)}
              onChange={(e) => {
                choose("");
                reset();
                select(
                  e.target.checked
                    ? [...ids, r.id]
                    : ids.filter((x) => x !== r.id),
                );
              }}
            />
            {label(r.id)}
          </label>
        ))}
      </div>
      {chosen && (
        <div className="bar">
          <select
            aria-label="Saved conversations"
            disabled={busy}
            value={thread?.id || ""}
            onChange={(e) => manage("thread", e.target.value)}
          >
            <option value="">New saved conversation</option>
            {threads.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} ({t.revision})
              </option>
            ))}
          </select>
          {thread && (
            <>
              <button
                disabled={busy}
                onClick={() => manage("rename_thread", thread.id)}
              >
                Rename conversation
              </button>
              <button
                disabled={busy}
                onClick={() => manage("remove_thread", thread.id)}
              >
                Delete conversation
              </button>
              {turns[0]?.position > 1 && (
                <button
                  disabled={busy}
                  onClick={() => manage("thread", thread.id, turns[0].position)}
                >
                  Load earlier turns
                </button>
              )}
            </>
          )}
          <small>Saved until a member is deleted or re-indexed.</small>
        </div>
      )}
      {turns.length > 0 && (
        <div>
          <div className="bar">
            <strong>Workspace conversation</strong>
            <button disabled={busy} onClick={reset}>
              New conversation
            </button>
          </div>
          {turns
            .slice(0, result ? -1 : undefined)
            .map(({ q, result: old }, i) => (
              <details className="box" key={i}>
                <summary>{q}</summary>
                {old.answers.map((a) => (
                  <p key={a.repo}>
                    {label(a.repo)} · {a.text}
                  </p>
                ))}
                {old.claims?.map((c) => <p key={c}>{c}</p>)}
                {old.hits.map((h, j) => (
                  <details key={h.repo + h.id}>
                    <summary>
                      [{j + 1}] {label(h.repo)} · {h.path} L{h.start}–{h.end}
                    </summary>
                    <pre>{h.text}</pre>
                  </details>
                ))}
              </details>
            ))}
        </div>
      )}
      <div className="scope">
        <label>
          <input
            type="checkbox"
            checked={explain}
            disabled={busy}
            onChange={(e) => generate(e.target.checked)}
          />
          Generate explanation with the configured AI provider
        </label>
      </div>
      <form
        className="bar"
        onSubmit={async (e) => {
          e.preventDefault();
          set(null);
          warn("");
          pending(true);
          try {
            const answer = (await api("workspace", {
              ...scope,
              q,
              explain,
              context: chosen ? "" : turns.at(-1)?.result.context || "",
              thread_id: thread?.id || "",
              revision: thread?.revision || 0,
            })) as Result | null;
            if (answer) {
              if (answer.thread_id && answer.revision) {
                const next = {
                  id: answer.thread_id,
                  revision: answer.revision,
                  title:
                    threads.find((t) => t.id === answer.thread_id)?.title ||
                    q.slice(0, 100),
                };
                openThread(next);
                setThreads((old) => [
                  next,
                  ...old.filter((t) => t.id !== next.id),
                ]);
              }
              set(answer);
              remember(
                [
                  ...turns,
                  { q, result: answer, position: answer.revision || 1 },
                ].slice(-8),
              );
              setQ("");
            }
          } catch (e) {
            reset();
            warn(String(e));
          } finally {
            pending(false);
          }
        }}
      >
        <input
          aria-label="Search all indexed repositories"
          maxLength={2000}
          disabled={busy}
          required
          value={q}
          onChange={(e) => {
            set(null);
            setQ(e.target.value);
          }}
          placeholder={
            turns.length
              ? "Ask a follow-up or name another route"
              : "Which services use /orders?"
          }
        />
        <button disabled={busy || !q.trim() || !ids.length}>
          {busy ? "Checking sources…" : "Search workspace"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {result && (
        <>
          <h3>{turns.at(-1)?.q}</h3>
          {result.resolved !== turns.at(-1)?.q && (
            <p>Interpreted as “{result.resolved}”</p>
          )}
          {result.match && result.links.length > 0 && (
            <div className="box">
              <strong>
                {result.match === "semantic"
                  ? "Possible semantic match"
                  : "Matching contract"}{" "}
                · {result.links[0].key}
              </strong>
              {result.links[0].routes.map(([a, b]) => (
                <p key={a + b}>
                  {label(a)} may{" "}
                  {result.links[0].kind === "HTTP" ? "call" : "send to"}{" "}
                  {label(b)}.
                </p>
              ))}
            </div>
          )}
          {result.claims && (
            <>
              <h3>AI explanation</h3>
              {result.claims.length ? (
                result.claims.map((c) => (
                  <p className="box" key={c}>
                    {c}
                  </p>
                ))
              ) : (
                <p>
                  No verified explanation was available. Review the source
                  evidence below.
                </p>
              )}
            </>
          )}
          <h3>Source-backed answer</h3>
          {result.answers.map((a) => (
            <div key={a.repo} className="box">
              <strong>{label(a.repo)}</strong>
              <p>{a.text}</p>
            </div>
          ))}
          {result.answers.length > 1 && (
            <>
              <h3>Possible connections</h3>
              <p>
                {result.links.length
                  ? "Matching names and routes suggest links. Confirm each one in the code."
                  : "No shared literal contracts found in the scanned sources."}
              </p>
              {result.links.map((l) => (
                <article key={l.kind + l.key} className="box">
                  <strong>
                    {l.kind} · {l.key}
                  </strong>
                  {l.routes.map(([from, to]) => (
                    <div className="contract-flow" key={from + to}>
                      <span>{label(from)}</span>
                      <b>{l.kind === "HTTP" ? "may call" : "may send to"} →</b>
                      <span>{label(to)}</span>
                    </div>
                  ))}
                  {l.refs.map((r) => (
                    <details key={r.repo + r.role}>
                      <summary>
                        {label(r.repo)} → {r.role} · {r.path} L{r.line}
                      </summary>
                      <pre>{r.text}</pre>
                    </details>
                  ))}
                </article>
              ))}
              {result.truncated && <p>Showing the first 30 connections.</p>}
            </>
          )}
          <h3>Retrieved sources</h3>
          {result.hits.map((h, i) => (
            <details className="box" key={h.repo + h.id}>
              <summary>
                [{i + 1}] {label(h.repo)} · {h.path} L{h.start}–{h.end}
              </summary>
              <pre>{h.text}</pre>
            </details>
          ))}
        </>
      )}
      <h3>Compare file trees</h3>
    </section>
  );
}
