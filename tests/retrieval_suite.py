"""Second, fixed evaluation corpus. Relevance is labeled at file level, not claim level."""
import io
import json
import math
import time
import zipfile
import numpy as np
from indexer import build, search
from evidence import verify_hits

FILES={
    "routes.py":"""from shipping import dispatch_parcel
def confirm_order(order):
    return dispatch_parcel(order.address)
""",
    "shipping.py":"""from labels import print_label
def dispatch_parcel(address):
    return print_label(address)
""",
    "labels.py":"""def print_label(address):
    return address.upper()
""",
    "Invoice.java":"""class Invoice {
    int cents(int units, int centsPerUnit) {
        return units * centsPerUnit;
    }
}""",
    "web/cart.ts":"""export function removeProduct(items: string[], name:string) {
    return items.filter(product => product !== name)
}""",
    "database.sql":"CREATE TABLE parcels (tracking_id INTEGER PRIMARY KEY, destination TEXT);",
    "config.yaml":"delivery:\n  maximum_attempts: 4\n  retry_seconds: 12",
    "worker.py":"def resend_email(message):\n    return message.send()",
    "README.md":"# Fulfillment\nParcel labels and inventory adjustments are separate operations.",
    "tests/test_labels.py":"def test_postcode():\n    assert 'ab'.upper() == 'AB'",
    "warehouse.py":"def reserve_stock(product, count):\n    return product.available >= count",
    "account.ts":"export function initials(name:string){return name.charAt(0)}"
}
CASES=[
    ("print_label",["labels.py"]),
    ("What does confirm_order call?",["routes.py","shipping.py"]),
    ("impact of print_label",["shipping.py","routes.py"]),
    ("What are the execution dependencies of dispatch_parcel?",["shipping.py","labels.py"]),
    ("Where is the maximum_attempts configuration?",["config.yaml"]),
    ("Where is the parcels table defined?",["database.sql"]),
    ("How are units multiplied by centsPerUnit?",["Invoice.java"]),
    ("removeProduct",["web/cart.ts"]),
    ("Which symbol checks product availability to reserve stock?",["warehouse.py"]),
    ("What code sends an email message?",["worker.py"]),
    ("test_postcode",["tests/test_labels.py"]),
    ("Where does the application read the first character for initials?",["account.ts"]),
]


def evaluate(index, graph):
    results=[]
    for q, gold in CASES:
        start=time.perf_counter()
        hits=verify_hits(index,search(index,q,10,graph))
        paths=list(dict.fromkeys(h["path"] for h in hits))
        elapsed=1000*(time.perf_counter()-start)
        ranks=[i for i,path in enumerate(paths,1) if path in gold]
        ideal=sum(1/math.log2(i+2) for i in range(len(gold)))
        results.append([len(ranks)/len(gold),len(ranks)/10,1/ranks[0] if ranks else 0,
                        sum(1/math.log2(i+1) for i in ranks)/ideal,elapsed])
    matrix=np.array(results)
    return {"graph":graph,"questions":len(CASES),"files":len(FILES),"model":index["model"],
        "mean":dict(zip(["recall@10","precision@10","mrr","ndcg@10"],matrix[:,:4].mean(axis=0).round(4).tolist())),
        "ms":np.percentile(matrix[:,4],[50,95,99]).round(2).tolist()}


if __name__=="__main__":
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,"w") as z:
        for path,source in FILES.items():
            z.writestr(path,source)
    index=build(archive.getvalue(),{},lambda _:None)
    for enabled in (False,True):
        print(json.dumps(evaluate(index,enabled)))
