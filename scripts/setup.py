from pathlib import Path
import secrets

if not Path(".env").exists():
    with open(".env", "x") as f:
        f.write(
            Path(".env.example")
            .read_text()
            .replace("SERVICE_KEY=", "SERVICE_KEY=" + secrets.token_hex(32))
        )

values = Path(".env").read_text().splitlines()
with open(".env", "a") as f:
    for key in (
        "POSTGRES_PASSWORD",
        "RABBITMQ_PASSWORD",
        "REDIS_PASSWORD",
        "NEO4J_PASSWORD",
        "GRAFANA_PASSWORD",
        "GITHUB_WEBHOOK_SECRET",
    ):
        if not any(line.startswith(key + "=") for line in values):
            f.write("\n" + key + "=" + secrets.token_hex(24) + "\n")
