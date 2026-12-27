# Security Policy

## Supported Versions

Only the latest released line receives security fixes.

| Version | Supported |
| ------- | --------- |
| 0.3.x   | yes       |
| < 0.3   | no        |

## Reporting a Vulnerability

If you discover a security vulnerability, **do not open a public issue.**

Instead, report it privately to the maintainers through GitHub's private vulnerability reporting form on the repository.

You will receive an acknowledgement within a few business days, and we will coordinate a fix and disclosure timeline with you.

## Notes

- CartoCanvas downloads basemaps from third-party tile, WMS and MVT servers at runtime. Treat remote content as untrusted: decoded vector tiles and WMS responses are parsed defensively, and failures degrade gracefully instead of crashing the whole map.
- The package does not collect telemetry or transmit data beyond the explicit basemap requests you configure.
