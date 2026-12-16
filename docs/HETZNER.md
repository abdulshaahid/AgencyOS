# Hosting FyndBiz 360 on a shared Hetzner server

FyndBiz 360 runs on the same server as other sites. The server's own Nginx keeps ports 80 and 443 and serves
every site; FyndBiz runs in Docker, reachable only on localhost, and Nginx proxies its domain to it.

```
                    ┌─ other-site.com ─────────▶ existing app (127.0.0.1:3000, untouched)
 browser ─HTTPS─▶ Nginx
                    └─ app.example.com ─┬─ /api /admin /static ─▶ Django  127.0.0.1:8010 ─▶ PostgreSQL, Redis
                                        └─ everything else ─────▶ Next.js 127.0.0.1:3010     Celery worker + beat
```

The general Docker setup (pipeline, backups, rollbacks, settings) is in [`DEPLOYMENT.md`](DEPLOYMENT.md). This
page lists only what differs: `deploy/compose.hetzner.yml` replaces `deploy/compose.prod.yml` (no Caddy), and
Certbot issues the certificate.

## Will it fit?

A 4 GB / 2 vCPU server holds both. `compose.hetzner.yml` caps FyndBiz at about 2.3 GB in total (PostgreSQL
512 MB, API 640 MB with 2 workers, Celery 448 MB, web 384 MB, beat 192 MB, Redis 128 MB); real use at low traffic
is around 1–1.3 GB. A small Next.js site under pm2 uses about 150 MB, and the 2 GB swap file absorbs peaks.
Images are built by GitHub Actions, not on the server, so a deploy never competes with the live sites for memory.

## One-time setup

1. **DNS.** Add an `A` record for the FyndBiz domain (for example `app.example.com`, or the apex and `www`)
   pointing at the server's IPv4 address. Wait until `dig +short app.example.com` returns it.

2. **Server.** From your machine, copy the setup folder and run it as root:
   ```bash
   scp -r deploy/hetzner root@<server-ip>:/root/fyndbiz-setup
   ssh root@<server-ip> 'bash /root/fyndbiz-setup/setup-server.sh app.example.com you@example.com'
   ```
   It installs Docker and Compose, creates the `deploy` user and `/opt/fyndbiz`, adds the Nginx site
   `/etc/nginx/sites-available/fyndbiz` (other sites are left alone), and runs Certbot once DNS resolves.

3. **Deploy key for GitHub Actions.** On your machine:
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/fyndbiz-deploy -N "" -C fyndbiz-deploy
   ssh root@<server-ip> 'cat >> /home/deploy/.ssh/authorized_keys && chown deploy: /home/deploy/.ssh/authorized_keys && chmod 600 /home/deploy/.ssh/authorized_keys' < ~/.ssh/fyndbiz-deploy.pub
   ```

4. **Settings and secrets**, once, on the server:
   ```bash
   scp .env.example deploy/init-env.sh deploy@<server-ip>:/opt/fyndbiz/
   ssh deploy@<server-ip>
   cd /opt/fyndbiz && mkdir -p deploy && mv init-env.sh deploy/ && ./deploy/init-env.sh app.example.com
   echo 'DEPLOY_OVERLAY=deploy/compose.hetzner.yml' >> .env
   nano .env     # email/SMTP, Razorpay, Sentry as needed. ACME_EMAIL is not used here.
   ```
   **Save a copy of `.env` in your password manager** (it holds `FIELD_ENCRYPTION_KEY` and
   `POSTGRES_PASSWORD`; losing them locks you out of MFA secrets and the database).

5. **GitHub.** Repository **Settings → Environments → `production`**:

   | Kind | Name | Value |
   |---|---|---|
   | Variable | `DEPLOY_ENABLED` | `true` |
   | Variable | `DEPLOY_PATH` | `/opt/fyndbiz` |
   | Variable | `APP_URL` | `https://app.example.com` |
   | Secret | `DEPLOY_HOST` | the server's IP |
   | Secret | `DEPLOY_USER` | `deploy` |
   | Secret | `DEPLOY_SSH_KEY` | contents of `~/.ssh/fyndbiz-deploy` (the private key) |
   | Secret | `DEPLOY_KNOWN_HOSTS` | output of `ssh-keyscan -t ed25519 <server-ip>` |

6. **First deploy.** Push to `main`, or **Actions → Release → Run workflow**. The pipeline tests, builds the
   images, pushes them to GHCR, copies the stack files to `/opt/fyndbiz` and runs `./deploy/deploy.sh`. Then
   create the first administrator:
   ```bash
   ssh deploy@<server-ip>
   cd /opt/fyndbiz
   docker compose -f docker-compose.yml -f deploy/compose.hetzner.yml exec backend python manage.py createsuperuser
   ```
   Do not run `seed_demo` on a public site: its accounts share a published password.

7. **Nightly backups** (`crontab -e` as `deploy`), then copy `/opt/fyndbiz/backups` off the server:
   ```
   15 2 * * * cd /opt/fyndbiz && ./deploy/backup.sh nightly >> backups/backup.log 2>&1
   ```

## Without GitHub Actions (build on the server)

If you would rather not use the pipeline: `git clone` the repository into `/opt/fyndbiz` as `deploy`, do
step 4 there without the `scp`, leave `IMAGE_PREFIX` unset, and run `./deploy/deploy.sh`. It builds the images
on the server. The Next.js build needs about 1.5 GB for a few minutes, so expect the other sites to slow down
while it runs. Update later with `git pull && ./deploy/deploy.sh`.

## Everyday operations

Shorthand on the server: `alias dc='docker compose -f docker-compose.yml -f deploy/compose.hetzner.yml'`
(run in `/opt/fyndbiz`). Everything in [`DEPLOYMENT.md` → Everyday operations](DEPLOYMENT.md#everyday-operations)
applies; `deploy.sh`, `backup.sh` and `restore.sh` pick the overlay from `DEPLOY_OVERLAY` in `.env`.

| Task | Command |
|---|---|
| Memory per container | `docker stats --no-stream` |
| Nginx site / reload | `/etc/nginx/sites-available/fyndbiz`, then `nginx -t && systemctl reload nginx` (as root) |
| Certificate renewal | automatic (Certbot's systemd timer); check with `certbot renew --dry-run` |
| Web logs | `dc logs -f backend frontend` |

## Troubleshooting

- **502 Bad Gateway:** the containers are not up. `dc ps`, then `dc logs backend frontend`.
- **Sign-in does not stick:** the site is being opened over plain HTTP. Run the Certbot command from step 2.
- **`DisallowedHost` / CSRF errors:** `DOMAIN` and `APP_URL` in `.env` must match the address in the browser
  exactly (`https://`, with or without `www`). After changing them run `./deploy/deploy.sh`.
- **The other site went down after a deploy:** check `free -h` and `docker stats`; lower `WEB_CONCURRENCY` to 1
  in `.env` and redeploy.
