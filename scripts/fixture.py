from pathlib import Path
import zipfile

Path(".data").mkdir(exist_ok=True)
with zipfile.ZipFile(".data/RepoMind.zip", "w") as archive:
    for pattern in [
        "backend/src/**/*.java",
        "ai-service/*.py",
        "frontend/app/*.tsx",
        "frontend/app/*.css",
        "tests/*.py",
    ]:
        for file in Path(".").glob(pattern):
            archive.write(file)

with zipfile.ZipFile(".data/interview.zip", "w") as archive:
    archive.writestr("pricing.py", "def subtotal(items):\n    return sum(items)\n")
    archive.writestr("cart.py", "def checkout(items):\n    return subtotal(items)\n")
