"""Deterministic evidence regression set, independent of model availability."""

from evidence import validate, REJECT, verify_hits
from indexer import search, build
from test_local import archive

idx = build(
    archive(
        {
            "reader.py": """def read_upload(data: bytes):
    return decode(data)

def decode(data):
    return data.decode("UTF-8")
""",
            "billing.py": """def invoice(price):
    return price * 2
""",
        }
    ),
    {},
    lambda stage: None,
)
hits = verify_hits(idx, search(idx, "read_upload", 5))
assert hits[0]["path"] == "reader.py"
cases = [
    ("The `read_upload` parameter is bytes. [1]", True),
    ("It calls `decode`. [1]", True),
    ("The input is a string. [1]", False),
    ("Calls `charge_account`. [1]", False),
    ("Tests passed. [1]", False),
    ("It returns data.", False),
    ("Reads input [999]", False),
    ("It returns a boolean. [1]", False),
    ("The function uses Redis. [1]", False),
    ("The function never calls decode. [1]", False),
]
passed = sum(
    (validate(candidate, hits) != REJECT) == expected for candidate, expected in cases
)
print(
    f"Reference and claim checks: {passed}/{len(cases)}. Synthetic cases, no model scoring."
)
for key, value in [
    ("text", "fabricated"),
    ("start", 0),
    ("end", 9999),
    ("path", "missing"),
]:
    try:
        verify_hits(idx, [dict(hits[0], **{key: value})])
    except ValueError:
        continue
    raise AssertionError(key)
print("Rejected all four altered source references")
