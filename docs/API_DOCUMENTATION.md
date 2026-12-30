# Gateway contract

POST /api with Content-Type application/json, X-RepoMind set to 1 and same-origin cookies. Pass mode=login as a query parameter to start a development session. Use mode=logout to invalidate it. A missing session returns 401.

| op | Additional fields | Result |
|---|---|---|
| list | none | Repository metadata ordered newest first |
| import | name, branch, optional zip (base64) | id |
| overview | id | Paths, chunks and inferred edges |
| file | id, q (path) | JSON string |
| search | id, q | Up to ten excerpts |
| ask | id, topic, q | Answer, SHA and evidence |
| history | id, topic | Last fifty messages |
| topics | id | Saved conversations by latest message |
| rename | id, topic, q | Renames the topic to q unless already taken |
| diff | id, q | First page of changed files for a commit/SHA or pull/number reference |
| forget | id, topic | Clears thread |
| refresh, cancel, delete | id | Empty object |
| commits, pulls | id | GitHub titles and links |

Supply sha for snapshot reads to reject stale references. Unknown and foreign repositories return 404. Duplicate names on the same branch return 409. Poll list for job status. The private /action endpoint is for Spring only.

POST /hooks/github accepts GitHub push JSON with X-GitHub-Event, X-GitHub-Delivery and X-Hub-Signature-256. It verifies the exact bytes using GITHUB_WEBHOOK_SECRET. Valid new pushes queue a refresh of imports with the matching repository and branch. Replays, other events and deleted branches return zero queued jobs. Payload commit data never selects the archive. The worker fetches the current head. This route needs a reachable HTTPS endpoint for live deliveries. Do not expose the local development workspace.


## Streaming chat

Send POST /api?mode=stream with the workspace session cookie, X-RepoMind set to 1 and application/json. Use the repository ID, current SHA and a new UUID for each request.

```json
{"op":"ask","id":"REPO_ID","sha":"CURRENT_SHA","topic":"default","q":"What does subtotal return?","stream_id":"84b7d55e-a21f-4383-89e6-4432425237ac"}
```

Check the HTTP status before parsing SSE. Decode UTF-8 across packet boundaries. Ignore heartbeat comments. Each data event is JSON with status, claim, done or error. Claims can carry a status. Display claims provisionally until done supplies the stored entry. Treat EOF before done as interrupted and reload history before retrying. Use X-Trace-Id to look up the request in Zipkin.

To stop, POST /api with op set to stop and the same id and stream_id. The response includes a cancelled boolean. Cancellation is scoped to owner and repository in one API process. It cannot undo a database commit already underway. A changed index or conversation may require reopening before retrying.
