# nginx and TLS

One nginx container serves both environments. `system/nginx/start.sh` builds
its configuration from `system/.env` at startup.

## Routes

| HTTP address | Environment |
| --- | --- |
| `TESTING_HOST`, port `HTTP_PORT` | testing |
| `PRODUCTION_HOST`, port `HTTP_PORT` | production |
| any hostname, port `TESTING_PORT` (8080) | testing |
| any hostname, port `PRODUCTION_PORT` (8081) | production |

Other hostnames on `HTTP_PORT` get a 404. The two hostnames must differ.

| Path | Target |
| --- | --- |
| `/` | contest web server |
| `/admin/` | admin web server |
| `/ranking/<contest>/` | that contest's scoreboard, `GET` and `HEAD` only |
| `/ranking` | testing: redirects to `/ranking/testing/`; production: 404 |

Scoreboard routes appear and disappear within a few seconds of the contest's
ranking starting or stopping. No restart is needed.

## Exposure

Ports bind to `BIND_ADDRESS`, `127.0.0.1` by default. `/admin/` is served on
every route above, including the public hostname, and nginx does not filter
it by client address. Before binding to a public address, set strong
administrator passwords and restrict access with a firewall or VPN.

## TLS

TLS is off by default. To enable it:

1. Get one certificate that covers both hostnames.
2. Save the full chain as `system/certs/fullchain.pem` and the unencrypted key
   as `system/certs/privkey.pem`. Use real files: symlinks that point outside
   `system/certs/` do not resolve in the container. Git ignores this directory.
3. In `system/.env`, set the hostnames and `HTTPS_ENABLED=true`. Set
   `BIND_ADDRESS` if clients connect from other machines.
4. Recreate nginx:

   ```bash
   docker compose -f system/compose.yaml up -d --no-deps nginx
   ```

With TLS on, only `HTTPS_PORT` serves content, selected by hostname. Ports
`HTTP_PORT`, `TESTING_PORT` and `PRODUCTION_PORT` redirect to HTTPS, so both
hostnames must resolve for clients.

After renewing the certificate, replace both files and reload:

```bash
docker compose -f system/compose.yaml exec nginx nginx -s reload
```

nginx does not obtain or renew certificates.

## Troubleshooting

```bash
docker compose -f system/compose.yaml logs nginx
docker compose -f system/compose.yaml exec nginx nginx -t
```

A missing certificate file or an invalid hostname, `HTTPS_ENABLED` or
`HTTPS_PORT` stops the container with an `nginx-entrypoint: ERROR` line. A 502
means that environment's CMS service is stopped or still starting.
