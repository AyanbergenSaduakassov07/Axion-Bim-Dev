# Pilot TLS deployment

`apps/web/nginx.conf` listens on plain HTTP (port 80 inside the `web` container). For a pilot, put a TLS reverse proxy in front of it. Files: `deploy/Caddyfile.example`, `deploy/nginx-tls.conf.example`, `deploy/docker-compose.tls.yml`.

## Steps

1. Pick a hostname (for example `axiom.example.kz`) and point DNS (or internal DNS) at the server.
2. Set the env for the `api` service. The override sets `AXIOM_AUTH=on` and takes the host from `.env`:
   - `AXIOM_AUTH=on`. The API refuses to start with a non-loopback `AXIOM_ALLOWED_HOSTS` and auth off.
   - `AXIOM_ALLOWED_HOSTS=axiom.example.kz`. This is the only allowlist and it checks both Host and Origin, so it must equal the public hostname exactly.
3. Use Docker Compose 2.24.4 or newer for `!reset`. Set the hostname in the mounted config and start:
   `docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml up -d`
   `docker-compose.yml` is not modified. The override removes the host port bindings for `web` and `api`. Only the proxy publishes ports (80/443).
4. Check: `curl -I https://axiom.example.kz/` returns `Strict-Transport-Security`, and `http://` redirects to `https://`.

## Settings the proxy must carry

| Setting | Value | Why |
|---|---|---|
| HSTS | `max-age=31536000; includeSubDomains` | Browsers stay on HTTPS. Enable only after the cert works. |
| Body limit | >= 500 MB | `AXIOM_MAX_UPLOAD_MB` defaults to 500. If you raise it, raise the proxy limit too (Caddy `max_size`, nginx `client_max_body_size`). |
| Timeouts | >= 900 s | Jobs time out at 900 s; a shorter proxy timeout cuts long requests. |
| Host header | passed through unchanged | Otherwise `AXIOM_ALLOWED_HOSTS` rejects the request (`invalid_host`). |

## Sign-in throttling behind the proxy

The API reads `X-Forwarded-For` from right to left. The TLS override trusts only the web nginx (`AXIOM_WEB_IP=172.30.250.10`) and TLS proxy (`AXIOM_PROXY_IP=172.30.250.11`) by default. If `AXIOM_COMPOSE_SUBNET=172.30.250.0/24` conflicts with another network, change all three values together in `.env`. Choose two unused addresses inside the new subnet. Never trust the gateway or the entire subnet. Recreate an existing network with the same Compose files using `down` without `-v`, then `up -d`.

If another proxy sits in front of Caddy, configure it to overwrite the client's forwarded header with the observed client IP. Set `AXIOM_TRUSTED_PROXIES=192.0.2.8` in `.env` and put this global block before the site in the mounted Caddyfile. Replace the example address in both places with the upstream peer address Caddy sees.

```caddyfile
{
    servers {
        trusted_proxies static 192.0.2.8
        trusted_proxies_strict
    }
}
```

Without an upstream proxy, omit the block and leave `AXIOM_TRUSTED_PROXIES` unset. Base Compose uses the direct peer. `axiom doctor` rejects invalid IPs and CIDRs. Attempts are counted per name plus IP (5), per name (50) and per IP (20), with names normalised (NFKC, trimmed, case-folded), so one address cannot lock a named account out for everyone else.

## Certificates

- Public hostname: Let's Encrypt. Caddy does it automatically (ports 80 and 443 must be reachable from the internet). With nginx, use certbot and mount `fullchain.pem` and `privkey.pem` at `/etc/nginx/certs`.
- On-prem KZ hosting without internet access: use an internal CA. Either Caddy `tls internal` (Caddy's local CA; distribute its root certificate from the `caddy-data` volume to client machines), or a certificate from your organization's CA (`tls /certs/axiom.crt /certs/axiom.key`, or the nginx `ssl_certificate` lines). Clients must trust the CA root, or browsers show warnings.
- Avoid per-machine self-signed certs; HSTS makes them unusable.

## Using nginx instead of Caddy

In `deploy/docker-compose.tls.yml` change the `proxy` service to `image: nginx:1.27`, mount `./deploy/nginx-tls.conf.example:/etc/nginx/conf.d/default.conf:ro` and your certs at `/etc/nginx/certs:ro`.

The `proxy` service drops all capabilities except `NET_BIND_SERVICE`. nginx also needs `CHOWN`, `SETGID` and `SETUID` in its `cap_add`.

## Memory limits

The defaults are `AXIOM_API_MEM_LIMIT=10g` and `AXIOM_JOB_MEM_MB=8192`. On a smaller host set both in `.env`, for example `AXIOM_API_MEM_LIMIT=6g` and `AXIOM_JOB_MEM_MB=4096`. This leaves 2 GiB for the API and overhead with one worker at its limit. Allow more for concurrent workers. `web` is limited to 256 MB and `proxy` to 512 MB.

## Not covered

`src/axiom/preflight.py` cannot detect TLS, so nothing warns if you skip the proxy. Run the step 4 check yourself.
