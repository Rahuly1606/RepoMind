import { test } from "node:test";
import assert from "node:assert/strict";
import { readStream } from "../frontend/app/stream.ts";

function response(text, size = 1) {
  const bytes = new TextEncoder().encode(text);
  let pos = 0;
  return new Response(
    new ReadableStream({
      pull(controller) {
        if (pos >= bytes.length) {
          controller.close();
          return;
        }
        controller.enqueue(bytes.slice(pos, pos + size));
        pos += size;
      },
    }),
    { headers: { "Content-Type": "text/event-stream;charset=UTF-8" } },
  );
}

test("UTF-8 boundaries, CRLF, keepalives and coalesced events", async () => {
  for (const size of [1, 3, 16, 5000]) {
    const claims = [];
    const value = await readStream(
      response(
        ': ping\r\n\r\ndata: {"claim":"🧪 수량"}\r\n\r\ndata: {"done":{"sha":"012"}}\n\n',
        size,
      ),
      (e) => claims.push(e.claim),
    );
    assert.deepEqual(claims, ["🧪 수량"]);
    assert.equal(value.sha, "012");
  }
});

test("never treat partial events or transport failures as success", async () => {
  for (const text of [
    "",
    'data: {"claim":"partial"}\n\n',
    'data: {"done":{}',
    "data: {oops}\n\n",
    'data: {"error":"timeout"}\n\n',
  ]) {
    await assert.rejects(readStream(response(text), () => {}));
  }
  await assert.rejects(
    readStream(new Response("", { status: 429 }), () => {}),
    /limit/,
  );
  await assert.rejects(
    readStream(new Response("{}"), () => {}),
    /event stream/,
  );
  await assert.rejects(
    readStream(response("x".repeat(510000), 65536), () => {}),
    /too large/,
  );
});
