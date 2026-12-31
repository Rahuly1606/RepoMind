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

## Workspace query

POST /api with the usual session and X-RepoMind header. Get current selections from list.

```json
{"op":"workspace","q":"Which services use /orders?","selections":[{"id":"STORE_ID","sha":"STORE_SHA"},{"id":"API_ID","sha":"API_SHA"}]}
```

Supply one to six distinct IDs and nonempty snapshot hashes. The response contains answers, hits, links and truncated. Each answer carries a repository ID. Its bracketed number is a one-based index into hits across the entire response. Each link includes per-repository source references and zero or more possible source/destination ID pairs in routes. Resolve IDs against the selected repositories. Never display a result with a different selection. A missing or foreign repository returns 404. A stale or replaced snapshot returns 409. Invalid selections return 422. A failed repository aborts the whole request. Without a workspace_id, the operation writes no chat history.

## Saved workspaces

Use save_workspace with a name and the same selections array as workspace. The server verifies all current memberships and snapshot hashes in a single transaction. An invalid member rolls back the new group. A duplicate name for the same owner returns 409. Use workspaces to list owned groups and their current member IDs. Use remove_workspace with the group id to delete the selection and keep the repositories. A saved selection grants no additional permissions. Resolve member IDs against list before submitting each workspace query.

## Workspace follow-ups

A workspace result includes resolved and context. For custom selections, return the previous context unchanged with the next workspace request, the same selections and a new q. Set explain to true to request additional claims. The claims array may be empty when evidence, configuration or generation is insufficient. Each bracketed reference belongs to that turn's hits. The match field, when present, describes the first relationship as literal or semantic.

The signed context is readable by the client. It includes recent question fragments, a subject, a hash of owner and snapshot versions, and an expiry 30 minutes after issue. Treat it like conversation data. Do not log it or include it in a URL. Selection order can change. Reindexing even the same commit, changing membership, changing owners or altering the token invalidates the context. On 409 start a fresh question without context. On 422 specify a route, topic or symbol explicitly. Authorization still runs on every turn. Context is not an access credential.


## Persistent threads

For named workspaces, include workspace_id and the full selections array with every operation. Send workspace with q to create a thread. Send its returned thread_id and revision with the next question. Omit context for saved conversations. The server reconstructs context after checking membership and snapshot versions. Stale replies return 409. Concurrent replies sharing one revision cannot both commit.

| Operation | Additional fields | Behavior |
|---|---|---|
| threads | none | List current titles, IDs and revisions |
| thread | thread_id, optional before | Eight turns in chronological order. Pass the first position as before to load an older page |
| rename_thread | thread_id, revision, name | Rename a conversation |
| remove_thread | thread_id, revision | Delete the thread and all turns |

## Gateway account operations

POST JSON to /api with the X-RepoMind header and the current session. Set mode to profile to read the owner, displayName and lastLogin timestamp in milliseconds. For update-profile supply displayName with up to 80 characters. The owner is determined from the authenticated session. Use mode=logout-all to invalidate this session and reject previous sessions on their next API request.
