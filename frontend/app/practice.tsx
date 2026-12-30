import { useState } from "react";
type Span = {
  id: string;
  path: string;
  symbol: string;
  start: number;
  end: number;
  kind: string;
};
type Question = {
  prompt: string;
  answers: string[];
  evidence: Span[];
  followUp: string;
};
const ref = (s: Span) => s.path + " L" + s.start + "–" + s.end;
export function questions(chunks: Span[], edges: string[][]): Question[] {
  const byId = new Map(chunks.map((c) => [c.id, c]));
  const defs = chunks.filter((c) => c.symbol && c.kind !== "heading");
  const result: Question[] = [];
  const asked = new Set<string>();
  for (const c of defs) {
    if (asked.has(c.symbol)) continue;
    asked.add(c.symbol);
    const defsHere = defs.filter((d) => d.symbol === c.symbol);
    const paths = [...new Set(defsHere.map((d) => d.path))];
    if (paths.length === 1) {
      result.push({
        prompt:
          "Which file declares " +
          c.symbol +
          "? Enter the repository-relative path.",
        answers: paths,
        evidence: [c],
        followUp:
          "What responsibility does this declaration have, and which line supports your answer?",
      });
    }
    const callers = edges
      .filter(([, target]) => target === c.id)
      .map(([id]) => byId.get(id))
      .filter((x): x is Span => !!x?.symbol);
    if (callers.length) {
      result.push({
        prompt:
          "Name one symbol with an inferred call to " +
          c.symbol +
          ". Enter the symbol name.",
        answers: [...new Set(callers.map((x) => x.symbol))],
        evidence: [c, ...callers.slice(0, 4)],
        followUp:
          "How would you confirm the call at runtime? Consider aliases and dynamic dispatch.",
      });
    }
    if (result.length >= 10) break;
  }
  return result.slice(0, 10);
}

export default function Practice({
  chunks,
  edges,
  visit,
  save,
  sha,
}: {
  chunks: Span[];
  edges: string[][];
  visit: (s: Span) => void;
  save: (name: string, text: string) => void;
  sha: string;
}) {
  const [bank] = useState(() => questions(chunks, edges));
  const [position, advance] = useState(0);
  const [draft, edit] = useState("");
  const [records, record] = useState<{ input: string; correct: boolean }[]>([]);
  const current = bank[position];
  const score = records.filter((a) => a.correct).length;
  const graded = records[position];
  if (!bank.length)
    return (
      <p>
        Practice requires a named declaration. You can still ask about the
        indexed files below.
      </p>
    );
  return (
    <section className="box" aria-label="Source practice">
      <div className="bar">
        <h3>Source practice</h3>
        <i />
        <span>
          {records.length} of {bank.length} answered · {score} correct
        </span>
      </div>
      <progress value={records.length} max={bank.length} />
      {current ? (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (graded || !draft.trim()) return;
              const input = draft
                .trim()
                .replaceAll("\\", "/")
                .replace(/^\.\//, "");
              record((old) => [
                ...old,
                { input, correct: current.answers.includes(input) },
              ]);
            }}
          >
            <label>
              {current.prompt}
              <input
                aria-label="Practice answer"
                autoComplete="off"
                value={draft}
                onChange={(e) => edit(e.target.value)}
                required
                disabled={!!graded}
              />
            </label>
            {!graded && (
              <button className="primary" disabled={!draft.trim()}>
                Check answer
              </button>
            )}
          </form>
          {graded && (
            <div aria-live="polite">
              <strong>
                {graded.correct ? "Correct" : "Review the source"}
              </strong>
              <p>
                Accepted answers include{" "}
                {current.answers.slice(0, 5).join(", ")}.
              </p>
              {current.evidence.map((c) => (
                <button key={c.id} className="row" onClick={() => visit(c)}>
                  {ref(c)}
                </button>
              ))}
              <p>Follow-up for discussion · {current.followUp}</p>
              <button
                onClick={() => {
                  advance(position + 1);
                  edit("");
                }}
              >
                {position === bank.length - 1
                  ? "Finish practice"
                  : "Next question"}
              </button>
            </div>
          )}
        </>
      ) : (
        <>
          <h3>Practice complete</h3>
          <p>
            Exact file and symbol matches only. Inferred calls require review.
            Discussion questions are unscored.
          </p>
          <button
            onClick={() =>
              save(
                "practice.md",
                [
                  "# Source practice",
                  sha,
                  score + " of " + bank.length + " correct",
                  ...bank.map((q, i) =>
                    [
                      "## " + (i + 1) + ". " + q.prompt,
                      "Your response · " + records[i].input,
                      records[i].correct
                        ? "Correct"
                        : "Review · " + q.answers.join(", "),
                      q.evidence.map(ref).join(", "),
                      q.followUp,
                    ].join("\n\n"),
                  ),
                ].join("\n\n"),
              )
            }
          >
            Export feedback
          </button>
          <button
            onClick={() => {
              advance(0);
              record([]);
              edit("");
            }}
          >
            Restart practice
          </button>
        </>
      )}
    </section>
  );
}
