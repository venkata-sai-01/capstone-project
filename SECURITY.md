# Security and data handling

This repository is a local research prototype. Keep it on loopback. Use synthetic inputs for public demonstrations. Do not expose an unauthenticated demo to a network.

Report a suspected vulnerability to the project maintainer privately. Use GitHub private vulnerability reporting if enabled. Never include credentials, plate numbers, private footage, database dumps or raw logs in a public issue.

Store secrets in the ignored local environment. Rotate shared tokens with scripts/configure_api_access.py. Reset individual passwords with python -m src.services.accounts to revoke that account's active sessions. Protect the local data directory and backup locations with operating system permissions. The [release guide](docs/release.md) describes evidence encryption and its limits.
