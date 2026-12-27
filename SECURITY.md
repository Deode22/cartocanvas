# Security Policy

## Supported Versions

Only the latest released `0.2.x` line receives security fixes.

| Version | Supported |
| ------- | --------- |
| 0.2.x   | ✅        |
| < 0.2   | ❌        |

## Reporting a Vulnerability

If you discover a security vulnerability, **do not open a public issue.**

Instead, report it privately to the maintainers via the GitHub repository's
private vulnerability reporting form or by email to the security contact
listed in the repository metadata.

You will receive an acknowledgement within a few business days, and we will
coordinate a fix and disclosure timeline with you.

## Notes

- CartoCanvas downloads basemaps from third-party tile/WMS servers at runtime.
  Treat remote content as untrusted: decoded vector tiles and WMS responses are
  parsed defensively, and failures (a missing tile, a malformed response) degrade
  gracefully instead of crashing the whole map.
- The package does not collect telemetry or transmit data beyond the explicit
  basemap requests you configure.
