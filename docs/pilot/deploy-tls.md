# Pilot TLS deployment

`apps/web/nginx.conf` listens on plain HTTP (port 80 inside the `web` container). For a pilot, put a TLS reverse proxy in front of it. Files: `deploy/Caddyfile.example`, `deploy/nginx-tls.conf.example`, `deploy/docker-compose.tls.yml`.

## Steps

1. Pick a hostname (for example `axiom.example.kz`) and point DNS (or internal DNS) at the server.
2. Set the env for the `api` service. The override sets `AXIOM_AUTH=on` and takes the host from `.env`:
   - `AXIOM_AUTH=on`. The API refuses to start with a non-loopback `AXIOM_ALLOWED_HOSTS` and auth off.
   - `AXIOM_ALLOWED_HOSTS=axiom.example.kz`. This is the only allowlist and it checks both Host and Origin, so it must equal the public hostname exactly.
3. Copy the example config you want, set the hostname, and start:
   `docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml up -d`
   `docker-compose.yml` is not modified. The `web` and `api` ports stay bound to 127.0.0.1, so only the proxy is public (80/443).
4. Check: `curl -I https://axiom.example.kz/` returns `Strict-Transport-Security`, and `http://` redirects to `https://`.

## Settings the proxy must carry

| Setting | Value | Why |
|---|---|---|
| HSTS | `max-age=31536000; includeSubDomains` | Browsers stay on HTTPS. Enable only after the cert works. |
| Body limit | >= 500 MB | `AXIOM_MAX_UPLOAD_MB` defaults to 500. If you raise it, raise the proxy limit too (Caddy `max_size`, nginx `client_max_body_size`). |
| Timeouts | >= 900 s | Jobs time out at 900 s; a shorter proxy timeout cuts long requests. |
| Host header | passed through unchanged | Otherwise `AXIOM_ALLOWED_HOSTS` rejects the request (`invalid_host`). |

## Sign-in throttling behind the proxy

The API throttles sign-ins per client IP. Behind this proxy chain (Caddy, then the `web` nginx) the direct peer is the `web` container, so all users share one budget. The TLS override therefore pins the Compose network to `172.30.250.0/24` and trusts that range. If it collides with a network on your host, set `AXIOM_COMPOSE_SUBNET` in `.env`; both the network and the trusted range follow it. Put any further proxy in front of Caddy in `AXIOM_TRUSTED_PROXIES` (comma-separated IPs or CIDRs), which is added to the pinned range. A stack started before the range was pinned needs one `docker compose ... down` (without `-v`) before `up -d`, so the network is recreated. The API then reads the client address from `X-Forwarded-For`, but only when the direct peer is in that list, so a client cannot spoof it. Never trust a public range. Without the TLS override the list is empty and the direct peer address is used. `axiom doctor` rejects entries that are not an IP or CIDR. Attempts are counted per name plus IP (5), per name (50) and per IP (20), with names normalised (NFKC, trimmed, case-folded), so one address cannot lock a named account out for everyone else.

Note: the pinned range also contains the Docker gateway (`.1`). A local host user connecting to `127.0.0.1:8000` through docker-proxy arrives from that gateway address, so they can spoof `X-Forwarded-For` and get a fresh sign-in throttle budget per spoofed address. The range is still needed for host-nginx setups; the risk is limited to local host users.

The inner `web` nginx has the default 60 s `proxy_read_timeout` for `/api/`. Jobs are polled, but if a slow endpoint returns 504, raise it in `apps/web/nginx.conf`.

## Certificates

- Public hostname: Let's Encrypt. Caddy does it automatically (ports 80 and 443 must be reachable from the internet). With nginx, use certbot and mount `fullchain.pem` and `privkey.pem` at `/etc/nginx/certs`.
- On-prem KZ hosting without internet access: use an internal CA. Either Caddy `tls internal` (Caddy's local CA; distribute its root certificate from the `caddy-data` volume to client machines), or a certificate from your organization's CA (`tls /certs/axiom.crt /certs/axiom.key`, or the nginx `ssl_certificate` lines). Clients must trust the CA root, or browsers show warnings.
- Avoid per-machine self-signed certs; HSTS makes them unusable.

## Using nginx instead of Caddy

In `deploy/docker-compose.tls.yml` change the `proxy` service to `image: nginx:1.27`, mount `./deploy/nginx-tls.conf.example:/etc/nginx/conf.d/default.conf:ro` and your certs at `/etc/nginx/certs:ro`.

The `proxy` service drops all capabilities except `NET_BIND_SERVICE`. nginx also needs `CHOWN`, `SETGID` and `SETUID` in its `cap_add`.

## Memory limits

The `api` container is limited to 10 GB, above the 8192 MB default of `AXIOM_JOB_MEM_MB`. Set `AXIOM_API_MEM_LIMIT` in `.env` (for example `6g`) on a smaller host. `web` is limited to 256 MB and `proxy` to 512 MB.

## Not covered

`src/axiom/preflight.py` cannot detect TLS, so nothing warns if you skip the proxy. Run the step 4 check yourself.
