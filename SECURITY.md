# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `1.0.x` | Yes |

## Reporting a Vulnerability

If you discover a security vulnerability (for example, SSRF bypass, CSV parsing crash, or dependency exposure), please **do not** open a public issue first. Report it directly to:

- **Email:** `sagir.sifawamansur@gmail.com`

Please include reproduction steps, affected module paths, and expected vs. observed behavior. You will receive an acknowledgement promptly.

## Telemetry Threat Model & Hardening Controls
- **IIoT REST Endpoint (`adapters/telemetry.py`):** Restricts schemes to `http://` and `https://`, validates DNS resolution against loopback, private, link-local, multicast, and reserved IPv4/IPv6 ranges (`ipaddress`), binds outbound sockets directly to the validated IP while preserving TLS SNI/Host verification, blocks HTTP `3xx` redirects, caps payload reads at `1 MiB`, and keeps optional Bearer/API-key credentials masked and unlogged.
- **Public Cloud Deployment:** `.streamlit/secrets.toml` and `.env*` files are excluded via `.gitignore`.
