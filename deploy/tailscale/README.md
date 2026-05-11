# Tailscale tunnel for the GitHub webhook

Goal: GitHub.com needs a stable HTTPS URL to reach `localhost:8000`. We use Tailscale Funnel/Serve
because it requires no cloud account, no port-forward, and gives a permanent `*.ts.net` URL.

## One-time setup

```bash
sudo dnf install -y tailscale
sudo systemctl enable --now tailscaled
sudo tailscale up
tailscale serve --bg https / http://localhost:8000
```

Verify the public URL:

```bash
tailscale serve status
# expected: https://<machine>.<tailnet>.ts.net (ttl=…)  =>  http://127.0.0.1:8000
```

## GitHub webhook config

GitHub Org → Settings → Webhooks → Add webhook
- Payload URL: `https://<machine>.<tailnet>.ts.net/webhook`
- Content type: `application/json`
- Secret: value of `GITHUB_WEBHOOK_SECRET` from `~/.openclaw/.env`
- Which events: select **Pull requests**, **Pushes**, **Check runs**

## Stop / re-issue

```bash
tailscale serve --bg / off
tailscale serve --bg https / http://localhost:8000
```

## Why not ngrok / port-forward?

- ngrok URLs change on every restart.
- Direct port-forward exposes other localhost services to the public internet.
- Tailscale traffic is end-to-end WireGuard-encrypted between GitHub-side ingress and our box.
