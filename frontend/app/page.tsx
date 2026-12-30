"use client";
import { useState, useEffect, useRef } from "react";
import Practice from "./practice";
import { readStream } from "./stream";
import {
  Boxes,
  Plus,
  Sun,
  LogOut,
  RefreshCw,
  Trash2,
  GitBranch,
  ArrowRight,
  Search,
  Download,
} from "lucide-react";

type Repo = {
  id: string;
  name: string;
  branch: string;
  state: string;
  sha: string;
  busy: number;
  updated: number;
};
type Chunk = {
  id: string;
  path: string;
  start: number;
  end: number;
  symbol: string;
  kind: string;
  text?: string;
};
type Index = {
  files: Record<
    string,
    { language: string; lines: number; partial: boolean; chunks: Chunk[] }
  >;
  edges: string[][];
  languages: Record<string, number>;
  seconds: number;
  reused: number;
  skipped: number;
};
type Message = { q: string; answer: string; sha: string; hits: Chunk[] };
const tabs = [
  "Overview",
  "Source",
  "Architecture",
  "Ask AI",
  "Interview",
  "History",
  "Compare",
];
function download(name: string, text: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 500);
}
export default function Page() {
  const [auth, login] = useState("loading"),
    [repos, list] = useState<Repo[]>([]),
    [id, select] = useState("");
  const [tab, go] = useState("Overview"),
    [index, setIndex] = useState<Index>(),
    [error, warn] = useState("");
  const [light, toggle] = useState(false),
    [adding, add] = useState(false),
    [busy, setBusy] = useState(false);
  const [hits, results] = useState<Chunk[]>([]),
    [code, show] = useState(""),
    [focus, open] = useState<Chunk>();
  const [query, type] = useState(""),
    [topic, change] = useState("General"),
    [messages, history] = useState<Message[]>([]);
  const [node, pick] = useState(""),
    [other, compare] = useState<Index>(),
    [events, feed] = useState<{ title: string; url: string; ref: string }[]>(
      [],
    );
  const [diff, setDiff] = useState<
    {
      path: string;
      status: string;
      plus: number;
      minus: number;
      patch: string;
    }[]
  >([]);
  const [topics, setTopics] = useState<string[]>([]);
  const [workspaceHits, setWorkspaceHits] = useState<
    { repo: Repo; hit: Chunk }[]
  >([]);
  const generation = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const [pending, setPending] = useState<{
    question: string;
    status: string;
    claims: string[];
  }>();
  function stop() {
    controller.current?.abort();
    controller.current = null;
    setPending(undefined);
  }
  const [recent, remember] = useState<Chunk[]>([]);
  const fileRequest = useRef(0);
  const repo = repos.find((r) => r.id === id);
  useEffect(() => {
    stop();
    return () => controller.current?.abort();
  }, [id, repo?.sha, topic, tab]);
  async function api(op: string, data: object = {}, mode = "call") {
    const res = await fetch("/api?mode=" + mode, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-RepoMind": "1" },
      body: JSON.stringify({ op, id, topic, sha: repo?.sha || "", ...data }),
    });
    if (res.status === 401) {
      login(await res.json());
      return null;
    }
    if (!res.ok) {
      throw Error(
        (await res.json().catch(() => null))?.detail ||
          "Request failed · " + res.status,
      );
    }
    return res.json();
  }
  async function run(fn: () => Promise<void>) {
    warn("");
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      warn(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function refresh(mode = "call") {
    const items = await api("list", {}, mode);
    if (items) {
      list(items);
      login("ok");
    }
  }
  useEffect(() => {
    run(() => refresh());
  }, []);
  useEffect(() => {
    if (!repos.some((r) => r.busy)) return;
    const timer = setTimeout(
      () => refresh().catch((e) => warn(String(e))),
      1200,
    );
    return () => clearTimeout(timer);
  }, [repos]);
  useEffect(() => {
    const n = ++generation.current;
    setIndex(undefined);
    results([]);
    show("");
    open(undefined);
    pick("");
    history([]);
    compare(undefined);
    feed([]);
    setDiff([]);
    setTopics([]);
    setWorkspaceHits([]);
    remember([]);
    type("");
    if (repo?.sha)
      run(async () => {
        const data = await api("overview");
        if (n === generation.current) setIndex(data);
      });
  }, [id, repo?.sha]);
  useEffect(() => {
    if (repo?.sha && ["Ask AI", "Interview"].includes(tab)) {
      let active = true;
      run(async () => {
        const [h, names] = await Promise.all([api("history"), api("topics")]);
        if (active) {
          history(h || []);
          setTopics(names || []);
        }
      });
      return () => {
        active = false;
      };
    }
  }, [topic, tab, id, repo?.sha]);
  function visit(c: Chunk) {
    const n = generation.current;
    const request = ++fileRequest.current;
    run(async () => {
      const src = await api("file", { q: c.path });
      if (
        n !== generation.current ||
        request !== fileRequest.current ||
        src === null
      )
        return;
      go("Source");
      show(src);
      open(c);
      remember((old) =>
        [c, ...old.filter((x) => x.path !== c.path)].slice(0, 8),
      );
      setTimeout(
        () =>
          document.querySelector("mark")?.scrollIntoView({ block: "center" }),
        80,
      );
    });
  }
  function ask(q: string) {
    if (controller.current || busy || !q.trim() || !repo?.sha) return;
    const current = new AbortController();
    const stream_id = crypto.randomUUID();
    current.signal.addEventListener(
      "abort",
      () => {
        void fetch("/api", {
          method: "POST",
          keepalive: true,
          headers: { "Content-Type": "application/json", "X-RepoMind": "1" },
          body: JSON.stringify({ op: "stop", id, stream_id }),
        }).catch(() => {});
      },
      { once: true },
    );
    controller.current = current;
    setPending({ question: q, status: "Connecting…", claims: [] });
    warn("");
    const sha = repo.sha;
    void (async () => {
      try {
        const res = await fetch("/api?mode=stream", {
          method: "POST",
          signal: current.signal,
          headers: { "Content-Type": "application/json", "X-RepoMind": "1" },
          body: JSON.stringify({ op: "ask", id, topic, q, sha, stream_id }),
        });
        if (res.status === 401) {
          await refresh();
          return;
        }
        const m = await readStream<Message>(res, (event) => {
          if (controller.current !== current) return;
          setPending(
            (old) =>
              old && {
                ...old,
                status: event.status || old.status,
                claims: event.claim ? [...old.claims, event.claim] : old.claims,
              },
          );
        });
        if (controller.current !== current) return;
        if (
          m.sha !== sha ||
          m.q !== q ||
          !Array.isArray(m.hits) ||
          typeof m.answer !== "string"
        )
          throw Error("Invalid answer or stale snapshot.");
        history((old) => [...old, m]);
        setTopics((old) => [topic, ...old.filter((t) => t !== topic)]);
        type("");
      } catch (error) {
        if (!current.signal.aborted) warn(String(error));
      } finally {
        if (controller.current === current) {
          controller.current = null;
          setPending(undefined);
        }
      }
    })();
  }
  const files = Object.entries(index?.files || {}),
    chunks = files.flatMap(([, f]) => f.chunks);
  const symbols = chunks.filter((c) => c.symbol),
    lookup = new Map(chunks.map((c) => [c.id, c]));
  const center = node || index?.edges[0]?.[1] || chunks[0]?.id;
  const neighbors = (key: string, reverse: boolean) =>
    new Set(
      index?.edges
        .filter((e) => e[reverse ? 1 : 0] === key)
        .map((e) => e[reverse ? 0 : 1]),
    );
  const incoming = neighbors(center, true),
    outgoing = neighbors(center, false);
  const indirect = new Set(
    [...incoming]
      .flatMap((key) => [...neighbors(key, true)])
      .filter((key) => key !== center && !incoming.has(key)),
  );
  function report() {
    return [
      "# " + repo?.name,
      repo?.branch + " · " + repo?.sha,
      "## Languages by file",
      JSON.stringify(index?.languages),
      "## Source map",
      ...files.map(
        ([p, f]) =>
          "- " +
          p +
          " (" +
          f.lines +
          " lines) " +
          f.chunks
            .filter((c) => c.symbol)
            .map((c) => c.symbol + " L" + c.start)
            .join(", "),
      ),
      "## Inferred calls",
      ...index!.edges.map(([a, b]) =>
        [a, b]
          .map((k) => lookup.get(k)!.path + ":" + lookup.get(k)!.start)
          .join(" → "),
      ),
      "## Interview prompts",
      ...symbols
        .slice(0, 30)
        .map(
          (c) =>
            "How does " + c.symbol + " work? See " + c.path + ":" + c.start,
        ),
    ].join("\n");
  }
  function links(items: Chunk[]) {
    return items.map((c, i) => (
      <button className="row" key={c.id} onClick={() => visit(c)}>
        [{i + 1}] {c.path} · L{c.start}–{c.end}
      </button>
    ));
  }
  function nodes(keys: Set<string>) {
    return [...keys].slice(0, 60).map((k) => {
      const c = lookup.get(k)!;
      return (
        <button className="box" key={k} onClick={() => pick(k)}>
          {c.symbol || c.path}
          <small>
            {c.path}:{c.start}
          </small>
        </button>
      );
    });
  }
  return (
    <main className={light ? "light" : ""}>
      <header>
        <button
          className="brand"
          onClick={() => {
            select("");
            add(false);
          }}
        >
          <Boxes />
          RepoMind
        </button>
        <span> / &nbsp; Workspace</span>
        <i />
        <button title="Toggle theme" onClick={() => toggle(!light)}>
          <Sun />
        </button>
        {auth === "ok" && (
          <button
            title="Sign out"
            onClick={() =>
              run(async () => {
                await api("list", {}, "logout");
                location.reload();
              })
            }
          >
            <LogOut />
          </button>
        )}
      </header>
      {error && (
        <aside role="alert">
          {error}
          <button onClick={() => warn("")}>Dismiss</button>
        </aside>
      )}
      {busy && (
        <div className="loader" role="status">
          Working…
        </div>
      )}
      <section>
        {auth === "loading" ? (
          <p>Connecting to workspace…</p>
        ) : auth !== "ok" ? (
          <article>
            <Boxes size={46} />
            <h1>Understand your codebase.</h1>
            <p>
              Explore source, trace callers and ask questions with line
              references.
            </p>
            {auth === "local" ? (
              <button
                className="primary"
                onClick={() => run(() => refresh("login"))}
              >
                Open local workspace <ArrowRight />
              </button>
            ) : (
              <a href="/oauth2/authorization/github">Sign in with GitHub</a>
            )}
          </article>
        ) : adding ? (
          <article>
            <h2>Import repository</h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                run(async () => {
                  const file = data.get("archive") as File;
                  if (file.size > 20000000) throw Error("ZIP exceeds 20 MB");
                  const zip = file.size
                    ? await new Promise<string>((resolve, reject) => {
                        const reader = new FileReader();
                        reader.onload = () =>
                          resolve(String(reader.result).split(",")[1]);
                        reader.onerror = reject;
                        reader.readAsDataURL(file);
                      })
                    : "";
                  const result = await api("import", {
                    zip,
                    name: zip ? file.name : data.get("url"),
                    branch: data.get("branch"),
                  });
                  await refresh();
                  select(result.id);
                  go("Overview");
                  add(false);
                });
              }}
            >
              <label>
                GitHub repository
                <input
                  name="url"
                  placeholder="https://github.com/owner/repository"
                />
              </label>
              <label>
                Or use a local ZIP instead
                <input type="file" name="archive" accept=".zip" />
              </label>
              <label>
                Branch or snapshot label
                <input name="branch" required defaultValue="main" />
              </label>
              <p>
                Use trusted local data only. Remove credentials before
                importing.
              </p>
              <div>
                <button disabled={busy} className="primary">
                  Start indexing
                </button>{" "}
                <button type="button" onClick={() => add(false)}>
                  Cancel
                </button>
              </div>
            </form>
          </article>
        ) : !repo ? (
          <>
            <div className="bar">
              <h1>Repositories</h1>
              <i />
              <button className="primary" onClick={() => add(true)}>
                <Plus />
                Import repository
              </button>
            </div>
            {!repos.length && (
              <article>
                <GitBranch />
                <h2>Start with a repository</h2>
                <p>
                  Connect a GitHub branch or import a ZIP to build your source
                  map.
                </p>
              </article>
            )}
            {repos.map((r) => (
              <button
                className="row"
                key={r.id}
                onClick={() => {
                  select(r.id);
                  go("Overview");
                }}
              >
                <Boxes />
                {r.name}
                <i />
                <GitBranch />
                {r.branch}
                <small>{r.state}</small>
                <ArrowRight />
              </button>
            ))}
          </>
        ) : (
          <>
            <button onClick={() => select("")}>← Repositories</button>
            <div className="bar">
              <h2>{repo.name}</h2>
              <GitBranch />
              {repo.branch}
              <i />
              <small>{repo.state}</small>
              <button
                onClick={() =>
                  run(async () => {
                    await api(repo.busy ? "cancel" : "refresh");
                    await refresh();
                  })
                }
              >
                <RefreshCw />
                {repo.busy ? "Cancel" : "Re-index"}
              </button>
              <button
                title="Delete repository"
                onClick={() =>
                  confirm(
                    "Delete this repository and all its conversations?",
                  ) &&
                  run(async () => {
                    await api("delete");
                    select("");
                    await refresh();
                  })
                }
              >
                <Trash2 />
              </button>
            </div>
            {index && (
              <>
                <nav>
                  {tabs.map((t) => (
                    <button
                      key={t}
                      aria-current={t === tab}
                      onClick={() => {
                        go(t);
                        type("");
                      }}
                    >
                      {t}
                    </button>
                  ))}
                </nav>
                <div hidden={tab !== "Interview"}>
                  <Practice
                    key={repo.id + repo.sha}
                    chunks={chunks}
                    edges={index.edges}
                    visit={visit}
                    save={download}
                    sha={repo.sha}
                  />
                </div>
                {tab === "Overview" && (
                  <>
                    <p>
                      Snapshot · {repo.sha} ·{" "}
                      {new Date(repo.updated * 1000).toLocaleString()}
                    </p>
                    <div className="grid">
                      {Object.entries({
                        Files: files.length,
                        Lines: files.reduce((a, [, f]) => a + f.lines, 0),
                        "Symbol chunks": symbols.length,
                        "Inferred calls": index.edges.length,
                      }).map(([k, v]) => (
                        <div className="box" key={k}>
                          {k}
                          <h2>{v.toLocaleString()}</h2>
                        </div>
                      ))}
                    </div>
                    <div className="grid">
                      <div className="box">
                        <h3>Language distribution</h3>
                        {Object.entries(index.languages)
                          .sort((a, b) => b[1] - a[1])
                          .map(([lang, n]) => (
                            <p key={lang}>
                              {lang} · {n}
                              <progress value={n} max={files.length} />
                            </p>
                          ))}
                      </div>
                      <div className="box">
                        <h3>Index details</h3>
                        <p>
                          {chunks.length} chunks · {index.seconds}s processing
                        </p>
                        <p>
                          {index.reused} files reused · {index.skipped} skipped
                          entries
                        </p>
                        <p>
                          {files.filter(([, f]) => f.partial).length} files with
                          parsing issues
                        </p>
                        <button
                          onClick={() =>
                            download("PROJECT_INTERVIEW_CONTEXT.md", report())
                          }
                        >
                          <Download />
                          Export source map
                        </button>
                      </div>
                    </div>
                  </>
                )}
                {tab === "Source" && (
                  <>
                    <form
                      className="bar"
                      onSubmit={(e) => {
                        e.preventDefault();
                        run(async () =>
                          results(await api("search", { q: query })),
                        );
                      }}
                    >
                      <input
                        aria-label="Search"
                        placeholder="Search code or filter paths"
                        value={query}
                        onChange={(e) => {
                          type(e.target.value);
                          results([]);
                        }}
                      />
                      <button>
                        <Search />
                        Search
                      </button>
                    </form>
                    {recent.length > 0 && (
                      <div className="bar">
                        {recent.map((c) => (
                          <button
                            key={c.path}
                            title={c.path}
                            aria-current={c.path === focus?.path}
                            onClick={() => visit(c)}
                          >
                            {c.path.split("/").pop()}
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="split">
                      <div>
                        {hits.length
                          ? links(hits)
                          : files
                              .filter(([p]) =>
                                p.toLowerCase().includes(query.toLowerCase()),
                              )
                              .map(([p, f]) => (
                                <button
                                  className="row"
                                  key={p}
                                  onClick={() =>
                                    visit({
                                      ...f.chunks[0],
                                      path: p,
                                      start: 0,
                                      end: 0,
                                    })
                                  }
                                >
                                  {p}
                                </button>
                              ))}
                      </div>
                      <div>
                        {focus ? (
                          <>
                            <strong>{focus.path}</strong>
                            <div className="bar">
                              <button
                                onClick={() =>
                                  run(async () =>
                                    navigator.clipboard.writeText(code),
                                  )
                                }
                              >
                                Copy file
                              </button>
                              <select
                                aria-label="Jump to symbol"
                                value={focus.id || ""}
                                onChange={(e) => {
                                  const c = lookup.get(e.target.value);
                                  if (c) visit(c);
                                }}
                              >
                                <option value="">Jump to symbol</option>
                                {index.files[focus.path]?.chunks
                                  .filter((c) => c.symbol)
                                  .map((c) => (
                                    <option key={c.id} value={c.id}>
                                      {c.symbol} · L{c.start}
                                    </option>
                                  ))}
                              </select>
                              {focus.start > 0 && (
                                <>
                                  <button
                                    onClick={() => {
                                      pick(focus.id);
                                      go("Architecture");
                                    }}
                                  >
                                    Trace callers
                                  </button>
                                  <button
                                    onClick={() => {
                                      go("Ask AI");
                                      type(
                                        "Explain " +
                                          focus.symbol +
                                          " in " +
                                          focus.path +
                                          " lines " +
                                          focus.start +
                                          "–" +
                                          focus.end,
                                      );
                                    }}
                                  >
                                    Ask about lines
                                  </button>
                                </>
                              )}
                            </div>
                            <pre>
                              {code.split(/\r?\n/).map((line, i) => {
                                const Tag =
                                  i + 1 >= focus.start && i + 1 <= focus.end
                                    ? "mark"
                                    : "div";
                                return (
                                  <Tag key={i}>
                                    <b>{i + 1}</b>
                                    {line}
                                  </Tag>
                                );
                              })}
                            </pre>
                          </>
                        ) : (
                          <p>
                            Select a file or search result to view its source.
                          </p>
                        )}
                      </div>
                    </div>
                  </>
                )}
                {tab === "Architecture" && (
                  <>
                    <p>
                      Inferred from unique names and call syntax. Select a node
                      to trace impact. Up to 60 per column.
                    </p>
                    <select
                      aria-label="Symbol"
                      value={center}
                      onChange={(e) => pick(e.target.value)}
                    >
                      {chunks.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.symbol} · {c.path}:{c.start}
                        </option>
                      ))}
                    </select>
                    <div className="grid">
                      {[indirect, incoming, new Set([center]), outgoing].map(
                        (s, i) => (
                          <div key={i}>
                            <h3>
                              {
                                [
                                  "Indirect callers →",
                                  "Direct callers →",
                                  "Selected →",
                                  "Possible calls",
                                ][i]
                              }
                            </h3>
                            {nodes(s)}
                            {i === 2 && (
                              <button
                                onClick={() => visit(lookup.get(center)!)}
                              >
                                View source
                              </button>
                            )}
                          </div>
                        ),
                      )}
                    </div>
                  </>
                )}
                {["Ask AI", "Interview"].includes(tab) && (
                  <>
                    <div className="bar">
                      <h3>{topic}</h3>
                      <select
                        aria-label="Saved conversations"
                        disabled={busy}
                        value={topic}
                        onChange={(e) => change(e.target.value)}
                      >
                        {[...new Set([topic, ...topics])].map((t) => (
                          <option key={t}>{t}</option>
                        ))}
                      </select>
                      <button
                        disabled={busy || !!pending || !messages.length}
                        onClick={() => {
                          const name = prompt(
                            "Rename conversation",
                            topic,
                          )?.trim();
                          if (name && name !== topic)
                            run(async () => {
                              await api("rename", { q: name });
                              change(name);
                            });
                        }}
                      >
                        Rename
                      </button>
                      <button
                        disabled={busy}
                        onClick={() => {
                          const t = prompt(
                            "Conversation name to open or create",
                          );
                          if (t) change(t);
                        }}
                      >
                        Switch conversation
                      </button>
                      <button
                        onClick={() =>
                          download(
                            "conversation.json",
                            JSON.stringify(messages, null, 2),
                          )
                        }
                      >
                        Export
                      </button>
                      <button
                        disabled={!!pending}
                        onClick={() =>
                          confirm("Clear conversation?") &&
                          run(async () => {
                            await api("forget");
                            history([]);
                            setTopics((old) => old.filter((t) => t !== topic));
                          })
                        }
                      >
                        Clear
                      </button>
                    </div>
                    {tab === "Interview" &&
                      symbols.slice(0, 6).map((c) => (
                        <button
                          key={c.id}
                          disabled={busy || !!pending}
                          onClick={() =>
                            ask(
                              "Ask one technical interview question about " +
                                c.symbol +
                                " in " +
                                c.path +
                                ". Evaluate my next answer against the code.",
                            )
                          }
                        >
                          {c.symbol}
                        </button>
                      ))}
                    {messages.map((m, i) => (
                      <div key={i} className="box">
                        <strong>{m.q}</strong>
                        <p style={{ whiteSpace: "pre-wrap" }}>{m.answer}</p>
                        <button
                          onClick={() =>
                            run(async () =>
                              navigator.clipboard.writeText(m.answer),
                            )
                          }
                        >
                          Copy answer
                        </button>
                        <button
                          disabled={busy || !!pending || m.sha !== repo.sha}
                          onClick={() => ask(m.q)}
                        >
                          Ask again
                        </button>
                        <small>{m.sha}</small>
                        {m.sha === repo.sha && links(m.hits)}
                      </div>
                    ))}
                    {pending && (
                      <div className="box" aria-live="polite">
                        <strong>{pending.question}</strong>
                        {pending.claims.map((claim, i) => (
                          <p key={i}>{claim}</p>
                        ))}
                        <div className="bar">
                          <span>{pending.status}</span>
                          <i />
                          <button onClick={stop}>Stop generation</button>
                        </div>
                      </div>
                    )}
                    <form
                      className="bar"
                      onSubmit={(e) => {
                        e.preventDefault();
                        ask(query);
                      }}
                    >
                      <input
                        required
                        placeholder="Ask about a function or describe a flow…"
                        maxLength={2000}
                        disabled={!!pending}
                        value={query}
                        onChange={(e) => type(e.target.value)}
                      />
                      <button
                        disabled={busy || !!pending || !query.trim()}
                        className="primary"
                      >
                        Send <ArrowRight />
                      </button>
                    </form>
                    <p>
                      Requires a configured model. Check model claims against
                      source.
                    </p>
                  </>
                )}
                {tab === "History" && (
                  <>
                    {["commits", "pulls"].map((op) => (
                      <button
                        key={op}
                        onClick={() =>
                          run(async () => {
                            setDiff([]);
                            feed(await api(op));
                          })
                        }
                      >
                        Load GitHub {op}
                      </button>
                    ))}
                    {diff.length > 0 && (
                      <p>
                        First 30 files. Patches may be truncated by GitHub or
                        after 20,000 characters.
                      </p>
                    )}
                    {diff.map((f) => (
                      <details key={f.path} className="box">
                        <summary>
                          {f.path} · {f.status} +{f.plus} −{f.minus}
                        </summary>
                        <pre>{f.patch || "No text patch available"}</pre>
                      </details>
                    ))}
                    {events.map((x) => (
                      <div className="bar" key={x.url}>
                        <button
                          onClick={() =>
                            run(async () =>
                              setDiff(await api("diff", { q: x.ref })),
                            )
                          }
                        >
                          Inspect changes
                        </button>
                        <a href={x.url} target="_blank" rel="noreferrer">
                          {x.title}
                        </a>
                      </div>
                    ))}
                  </>
                )}
                {tab === "Compare" && (
                  <>
                    <form
                      className="bar"
                      onSubmit={(e) => {
                        e.preventDefault();
                        const n = generation.current;
                        run(async () => {
                          const found = [];
                          for (const r of repos.filter((r) => r.sha)) {
                            if (n !== generation.current) return;
                            const matches: Chunk[] = await api("search", {
                              id: r.id,
                              sha: r.sha,
                              q: query,
                            });
                            found.push(
                              ...matches
                                .slice(0, 3)
                                .map((hit) => ({ repo: r, hit })),
                            );
                          }
                          if (n === generation.current) setWorkspaceHits(found);
                        });
                      }}
                    >
                      <input
                        aria-label="Search all indexed repositories"
                        required
                        value={query}
                        onChange={(e) => type(e.target.value)}
                        placeholder="Search across indexed repositories"
                      />
                      <button disabled={busy}>Search workspace</button>
                    </form>
                    {workspaceHits.map(({ repo: r, hit }) => (
                      <details className="box" key={r.id + hit.id}>
                        <summary>
                          {r.name} · {r.branch} · {r.sha.slice(0, 8)} ·{" "}
                          {hit.path} L{hit.start}–{hit.end}
                        </summary>
                        <pre>{hit.text}</pre>
                      </details>
                    ))}
                    {repos
                      .filter((r) => r.sha && r.id !== id)
                      .map((r) => (
                        <button
                          key={r.id}
                          onClick={() =>
                            run(async () =>
                              compare(
                                await api("overview", { id: r.id, sha: r.sha }),
                              ),
                            )
                          }
                        >
                          {r.name} · {r.branch}
                        </button>
                      ))}
                    {!other ? (
                      <p>
                        Select another indexed repository or branch above.
                        Import a second snapshot if needed.
                      </p>
                    ) : (
                      <pre>
                        {[
                          ...new Set([
                            ...Object.keys(other.files),
                            ...Object.keys(index.files),
                          ]),
                        ]
                          .map((p) =>
                            !other.files[p]
                              ? "+ " + p
                              : !index.files[p]
                                ? "- " + p
                                : other.files[p].chunks
                                      .map((c) => c.id)
                                      .join() !==
                                    index.files[p].chunks
                                      .map((c) => c.id)
                                      .join()
                                  ? "~ " + p
                                  : "",
                          )
                          .filter(Boolean)
                          .join("\n") || "No file differences"}
                      </pre>
                    )}
                  </>
                )}
              </>
            )}
          </>
        )}
      </section>
    </main>
  );
}
