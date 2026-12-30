"""Small labeled contract selection probe. Requires local all-minilm."""

from dialogue import semantic
from test_workspace import FRONT, BACK, index
import workspace

cases = [
    ("Which web service handles client requests?", "GET /orders"),
    ("Where do subscribers receive published notifications?", "orders.created"),
    ("Which environment variable controls deployment settings?", "SHOP_REGION"),
    ("What message queue delivers jobs to the consumer?", "dispatch"),
    ("What is the weather in London?", None),
    ("Where are user profile passwords hashed?", None),
]
if __name__ == "__main__":
    links = workspace.analyze(
        [("web", index(FRONT)), ("api", index(BACK))], "orders", 2
    )["links"]
    correct = 0
    for q, target in cases:
        link = semantic(q, links, "all-minilm")
        key = link["key"] if link else None
        print(q, key, "expected", target)
        correct += int(key == target)
    print("Semantic selections", correct, "of", len(cases))
    if correct != len(cases):
        raise SystemExit("Unexpected semantic selection or abstention")
