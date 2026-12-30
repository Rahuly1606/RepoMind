# Call explorer and workspace contracts

A directed call edge links a parsed invocation to a uniquely named declaration. The Architecture tab shows two incoming levels and one outgoing level. Selecting a neighbor changes the root. View source opens declaration lines. Tree-sitter excludes ordinary comments and string literals from invocation detection. Overloads, recursion, aliases, continuations, unsupported grammars and dynamic dispatch can cause errors. Re-index older snapshots to regenerate edges.

Compare groups matching literal HTTP methods and paths, topics, queues, SQL tables, configuration keys and imports. A caller and server, or a sender and listener, produce a possible directed connection. Shared imports and configuration keys alone carry no direction. Expand a reference to see the exact line. The analysis cannot confirm network traffic, service identity or runtime configuration.

Extraction uses syntax-aware comment filtering and bounded line patterns. Each snapshot retains up to 3,000 signals. Lines longer than 1,500 characters are skipped. Multiline declarations, computed URLs and aliases may be missed. A string containing example code may create a false match. Up to 30 matching groups are shown, with one example per repository and role. Neo4j stores versioned Contract nodes with a key digest and REFERENCES edges with roles and line numbers. The workspace uses the authorized snapshot copies so graph downtime does not prevent analysis.

## Static resolution

For Python, the resolver follows module-level imports, renamed imports, package-relative imports and module-qualified calls. It prefers local declarations, skips competing definitions and conservatively drops names shadowed by function arguments or assignments. Dynamic imports, re-exports and type-directed dispatch are unresolved. Other languages use parsed calls and prefer the same file before checking unique names in the same language.

For HTTP, a literal path can connect to a single compatible route template with the same method and segment count. An exact server path wins. Conflicting template shapes are left unresolved. A placeholder consumes one nonempty segment. Matching is bounded to 128 candidate templates per method and segment count.
