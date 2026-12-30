# Setup choices

Follow README.md for PowerShell. On Linux or macOS use the same dependency and build commands with python3 and start with sh scripts/local.sh. This script is unverified. For developer prerequisites consult [Spring Boot 3.5 system requirements](https://docs.spring.io/spring-boot/3.5/system-requirements.html) and [Next installation](https://nextjs.org/docs/app/getting-started/installation).

Both launchers generate an internal secret on each run. Configure provider variables in your shell before starting. Native mode ignores .env. The Compose setup script creates .env only if absent. The service defaults to a 20 MB repository limit, 250 KB per file, 5000 archive entries and a 180 second parsing budget. MAX_REPOSITORY_SIZE, MAX_FILE_SIZE, MAX_FILES and INDEX_TIMEOUT change the Python checks. The browser and gateway have independent request limits.
