# Self-Hosted Anki Sync Server (Docker)

Minimal, rootless, read-only Docker deployment of the official `anki.syncserver` (`anki==26.9.5`) so your Desktop Anki and Android AnkiDroid sync decks and compressed WebP diagrams directly through your own HTTPS server.

## Quick Deploy

```bash
mkdir -p data && chown -R 10001:10001 data
cp .env.example .env
# Edit .env to set your username and strong password
chmod 600 .env
docker compose up -d --build
```

Include `nginx-snippet.conf` inside your HTTPS Nginx `server {}` block and reload Nginx (`nginx -t && nginx -s reload`).

## Client Setup
- **Endpoint URL**: `https://your-domain.example.com/anki-sync/` (keep the trailing slash)
- **Anki Desktop**: Tools → Preferences → Syncing → Self-hosted sync server
- **AnkiDroid**: Settings → Sync → Custom sync server
