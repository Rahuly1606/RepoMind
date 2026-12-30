type Update = {
  status?: string;
  claim?: string;
  error?: string;
  done?: unknown;
};

export async function readStream<T>(
  response: Response,
  update: (event: Update) => void,
): Promise<T> {
  if (!response.ok) {
    const errors: Record<number, string> = {
      401: "Session expired. Sign in again.",
      403: "Access denied.",
      409: "Snapshot or conversation changed. Reopen the repository.",
      422: "Enter a valid question.",
      429: "Request limit reached. Retry next minute.",
      503: "The configured model is unavailable.",
    };
    throw Error(
      errors[response.status] || "Chat unavailable (" + response.status + ")",
    );
  }
  if (
    !response.body ||
    !response.headers.get("content-type")?.includes("text/event-stream")
  )
    throw Error("Expected an event stream");
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let pending = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      if (pending.length > 500000) throw Error("Stream event too large");
      let end;
      while ((end = pending.match(/\r?\n\r?\n/))) {
        const lines = pending.slice(0, end.index).split(/\r?\n/);
        pending = pending.slice(end.index! + end[0].length);
        const payload = lines
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5))
          .join("\n");
        if (!payload) continue;
        const event: Update = JSON.parse(payload);
        if (event.error) throw Error(event.error);
        if (event.done) return event.done as T;
        update(event);
      }
      if (done)
        throw Error(
          "Stream interrupted. Check conversation history before retrying.",
        );
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
