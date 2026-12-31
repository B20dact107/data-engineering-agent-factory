# Security Policy

## Reporting a Vulnerability
If you discover a security vulnerability (for example command injection, path traversal in `defactory-mcp`, secret exposure, or unsafe container configuration), please **do not** open a public issue with exploit details.

Instead, report it privately via GitHub Security Advisories on this repository (or contact the repository maintainer directly) with:
- Affected component and commit SHA
- Minimal reproduction steps
- Potential impact and suggested mitigation

## Security Hygiene Rules
- Never commit API keys, tokens, `.env` files, or production credentials.
- Development passwords inside `infra/docker-compose.yml` are strictly for ephemeral local/CI test containers.
- Do not bypass `ownership.yaml`, ArchUnit rules, or path-traversal checks in `mcp/defactory_mcp.py`.
