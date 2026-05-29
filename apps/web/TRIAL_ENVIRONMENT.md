# FinSight Trial Environment

This frontend keeps two separate entry points:

| Purpose | Port | Process | Notes |
| --- | ---: | --- | --- |
| Development view | 5173 | Vite dev server | Hot reload, for ongoing development. |
| Trial view | 1349 | `scripts/trial-server.mjs` | Serves built `dist` and proxies APIs. |

## Public Access

The public Synology reverse proxy for the isolated trial view should point to the trial port:

| Field | Value |
| --- | --- |
| Source protocol | HTTPS |
| Source host | `arthurmao.synology.me` |
| Source port | `8666` |
| Destination protocol | HTTP |
| Destination host | `192.168.2.121` |
| Destination port | `1349` |

The customer URL is:

```text
https://arthurmao.synology.me:8666/
```

The public Synology reverse proxy for the main development view can point to the Vite dev server:

| Field | Value |
| --- | --- |
| Source protocol | HTTPS |
| Source host | `arthurmao.synology.me` |
| Source port | `8276` |
| Destination protocol | HTTP |
| Destination host | `192.168.2.121` |
| Destination port | `5173` |

The development URL is:

```text
https://arthurmao.synology.me:8276/
```

Because `5173` is the Vite dev server, HMR uses WebSocket. In Synology reverse proxy, open the `Custom Header` tab and add:

| Header name | Value |
| --- | --- |
| `Upgrade` | `$http_upgrade` |
| `Connection` | `upgrade` |

Start the dev server with public HMR settings so the browser connects back through the HTTPS proxy instead of trying local `ws://...:5173`:

```bash
cd /home/maoyd/finsight/finall_all_front_0516/front
FINSIGHT_PUBLIC_HOST=arthurmao.synology.me \
FINSIGHT_PUBLIC_HMR_PROTOCOL=wss \
FINSIGHT_PUBLIC_HMR_CLIENT_PORT=8276 \
npm run dev -- --host 0.0.0.0 --port 5173
```

If the page loads but hot reload does not work, open browser devtools and check whether the HMR websocket is trying to connect to `wss://arthurmao.synology.me:8276`.

## Local Commands

Start or republish the trial build:

```bash
cd /home/maoyd/finsight/finall_all_front_0516/front
npm run trial:start
```

Stop the trial server:

```bash
cd /home/maoyd/finsight/finall_all_front_0516/front
npm run trial:stop
```

Check health:

```bash
curl http://127.0.0.1:1349/__trial_health
```

Check service status:

```bash
cd /home/maoyd/finsight/finall_all_front_0516/front
npm run trial:status
```

## API Proxy Map

The trial server mirrors the Vite proxy rules so production-like builds keep the same relative API paths:

| Request prefix | Upstream |
| --- | --- |
| `/api/chat` | `http://127.0.0.1:10081` |
| `/api/wiki` | `http://127.0.0.1:10081` |
| `/api/analysis` | `http://127.0.0.1:10081` |
| `/api/factchecker` | `http://127.0.0.1:10081` |
| `/api/tracking` | `http://127.0.0.1:10081` |
| `/api/legal` | `http://127.0.0.1:10081` |
| `/api/settings` | `http://127.0.0.1:10081` |
| `/api/system` | `http://127.0.0.1:10081` |
| `/api/downloads` | `http://127.0.0.1:10081` |
| `/api/workflow` | `http://127.0.0.1:10081` |
| `/api/pdf_page` | `http://127.0.0.1:10081` |
| `/api/source` | `http://127.0.0.1:10081` |
| `/api/*` | `http://127.0.0.1:8000/*` after stripping `/api` |
| `/pdfapi/*` | `http://127.0.0.1:5000/api/*` |

Related backend/runtime ports found in the project and current process table:

| Port | Role |
| ---: | --- |
| 10081 | FinSight FastAPI aggregate backend |
| 8000 | Report finder / PDF download service |
| 5000 | PDF parsing Flask service |
| 8002 | VLM API used by PDF parsing |
| 8003 | MinerU API used by PDF parsing |
| 8642 | Hermes `finsight_assistant` |
| 8649 | Hermes `finsight_factchecker` |
| 8650 | Hermes `finsight_tracking` |
| 8651 | Hermes `finsight_analysis` |
| 8652 | Hermes `finsight_legal` |

## Notes

The trial server runs as the user-level `finsight-trial.service` systemd service:

```bash
systemctl --user status finsight-trial.service --no-pager
```

The service is enabled and configured with `Restart=always`. User lingering is enabled, so the service can continue after logout and start with the user manager after reboot.
