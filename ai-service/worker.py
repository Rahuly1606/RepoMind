from distributed import consume, migrate
from main import process

if __name__ == "__main__":
    migrate()
    consume(process)
