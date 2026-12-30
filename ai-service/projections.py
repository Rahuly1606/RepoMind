"""Version-scoped search indexes. No source text is sent to secondary databases."""

import hashlib
import json
import os
import uuid
import logging

import httpx
import redis

VECTOR = os.getenv("QDRANT_URL")
GRAPH = os.getenv("NEO4J_HTTP")
CACHE = (
    redis.from_url(
        os.environ["REDIS_URL"], socket_connect_timeout=0.4, socket_timeout=0.6
    )
    if os.getenv("REDIS_URL")
    else None
)
LOG = logging.getLogger("indexes")


def cypher(statement, **params):
    result = (
        httpx.post(
            GRAPH + "/db/neo4j/tx/commit",
            auth=("neo4j", os.environ["NEO4J_PASSWORD"]),
            json={"statements": [{"statement": statement, "parameters": params}]},
            timeout=30,
        )
        .raise_for_status()
        .json()
    )
    if result["errors"]:
        raise RuntimeError("graph query failed")
    return [r["row"] for r in result["results"][0]["data"]]


def project(index):
    version = index["version"]
    chunks = [c for f in index["files"].values() for c in f["chunks"]]
    if VECTOR and index["model"]:
        url = VECTOR + "/collections/rm_" + version
        with httpx.Client(timeout=40) as client:
            if client.get(url).status_code == 404:
                client.put(
                    url,
                    json={
                        "vectors": {
                            "size": len(chunks[0]["vector"]),
                            "distance": "Cosine",
                        }
                    },
                ).raise_for_status()
            for start in range(0, len(chunks), 100):
                points = [
                    dict(
                        id=str(uuid.uuid5(uuid.NAMESPACE_URL, c["id"])),
                        vector=c["vector"],
                        payload={"chunk": c["id"]},
                    )
                    for c in chunks[start : start + 100]
                ]
                client.put(
                    url + "/points?wait=true", json=dict(points=points)
                ).raise_for_status()
            if client.post(
                url + "/points/count", json={"exact": True}
            ).raise_for_status().json()["result"]["count"] != len(chunks):
                raise RuntimeError("incomplete vectors")
        index["qdrant"] = True
    if GRAPH:
        cypher(
            "CREATE CONSTRAINT rm_identity IF NOT EXISTS FOR (n:Chunk) REQUIRE (n.version,n.id) IS UNIQUE"
        )
        for start in range(0, len(chunks), 500):
            cypher(
                """UNWIND $ids AS id MERGE (:Chunk {version:$version,id:id})""",
                ids=[c["id"] for c in chunks[start : start + 500]],
                version=version,
            )
        for start in range(0, len(index["edges"]), 500):
            cypher(
                """UNWIND $edges AS e MATCH (a:Chunk {version:$version,id:e[0]}),
                (b:Chunk {version:$version,id:e[1]}) MERGE (a)-[:POSSIBLY_CALLS]->(b)""",
                edges=index["edges"][start : start + 500],
                version=version,
            )
        index["neo4j"] = True


def neighbors(index, ids):
    if GRAPH and index.get("neo4j"):
        try:
            return cypher(
                """UNWIND $ids AS id MATCH (a:Chunk {version:$version,id:id})
                -[:POSSIBLY_CALLS]-(b:Chunk {version:$version})
                WITH DISTINCT a,b RETURN CASE WHEN (a)-[:POSSIBLY_CALLS]->(b) THEN a.id ELSE b.id END,
                CASE WHEN (a)-[:POSSIBLY_CALLS]->(b) THEN b.id ELSE a.id END LIMIT 500""",
                version=index["version"],
                ids=list(ids),
            )
        except (httpx.HTTPError, RuntimeError):
            LOG.warning("graph fallback")
    return index["edges"]


def dense(index, vector):
    if VECTOR and index.get("qdrant"):
        try:
            response = httpx.post(
                VECTOR + "/collections/rm_" + index["version"] + "/points/query",
                json=dict(
                    query=vector, limit=50, with_payload=True, score_threshold=0.0
                ),
                timeout=4,
            )
            return [
                p["payload"]["chunk"]
                for p in response.raise_for_status().json()["result"]["points"]
            ]
        except httpx.HTTPError:
            LOG.warning("vector fallback")
    return None


def cached(index, query, k, compute):
    if CACHE is None or not index.get("version"):
        return compute()
    key = "rm:" + index["version"]
    import rerank
    field = hashlib.sha256(json.dumps([query,k,rerank.MODEL if rerank.DIR else "base",index["model"]]).encode()).hexdigest()
    try:
        ids = CACHE.hget(key, field)
        if ids:
            from indexer import source

            files = index["files"]
            chunks = {c["id"]: c for f in files.values() for c in f["chunks"]}
            return [
                dict(
                    {k: v for k, v in chunks[i].items() if k != "vector"},
                    text=source(files, chunks[i])[:3000],
                )
                for i in json.loads(ids)
            ]
    except (redis.RedisError, KeyError, ValueError):
        LOG.warning("cache miss after read error")
    hits = compute()
    try:
        CACHE.pipeline().hset(key, field, json.dumps([h["id"] for h in hits])).expire(
            key, 300
        ).execute()
    except redis.RedisError:
        LOG.warning("cache write skipped")
    return hits


def discard(version):
    if CACHE is not None:
        CACHE.delete("rm:" + version)
    if VECTOR:
        response = httpx.delete(VECTOR + "/collections/rm_" + version, timeout=10)
        if response.status_code != 404:
            response.raise_for_status()
    if GRAPH:
        cypher("MATCH (c:Chunk {version:$version}) DETACH DELETE c", version=version)
