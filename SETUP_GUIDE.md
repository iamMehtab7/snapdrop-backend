# SnapDrop — Complete Setup Guide
## Local Testing (VS Code) → Production Deployment

---

# PART 1 — LOCAL TESTING ON YOUR LAPTOP (Windows + VS Code)

---

## STEP 1 — Install VS Code

1. Go to https://code.visualstudio.com
2. Download and install it
3. Open VS Code

---

## STEP 2 — Install VS Code Extensions

Press `Ctrl + Shift + X` → search and install these 4 extensions:

| Extension | Publisher | Why |
|---|---|---|
| **Python** | Microsoft | Run & debug Python |
| **Pylance** | Microsoft | Autocomplete for Python |
| **Live Server** | Ritwick Dey | Open index.html in browser instantly |
| **REST Client** | Huachao Mao | Test your API inside VS Code |

---

## STEP 3 — Install Python

1. Go to https://python.org/downloads
2. Download **Python 3.11 or 3.12**
3. Run installer
4. ⚠️ **CHECK "Add Python to PATH"** before clicking Install

Verify in VS Code terminal (`Ctrl + ~`):
```
python --version
```
Should show: `Python 3.11.x`

---

## STEP 4 — Install FFmpeg

FFmpeg merges video + audio (YouTube sends them separately).

1. Go to https://ffmpeg.org/download.html
2. Click **Windows builds from gyan.dev**
3. Download `ffmpeg-release-essentials.zip`
4. Extract → paste folder to `C:\ffmpeg`
5. Add to PATH:
   - Search **"Environment Variables"** in Start Menu
   - Click **Environment Variables**
   - Under System Variables → find **Path** → click **Edit**
   - Click **New** → type `C:\ffmpeg\bin`
   - Click OK → OK → OK
6. **Restart VS Code** after this step

Verify in VS Code terminal:
```
ffmpeg -version
```
Should print FFmpeg version info ✅

---

## STEP 5 — Create Project Folder & Open in VS Code

1. Create folder `C:\snapdrop`
2. Copy `index.html` and `main.py` into it
3. In VS Code: **File → Open Folder → select C:\snapdrop**

Your VS Code sidebar should show:
```
📁 SNAPDROP
  ├── index.html
  └── main.py
```

---

## STEP 6 — Install Python Libraries

Press **`Ctrl + ~`** to open VS Code terminal, then run:
```
pip install fastapi uvicorn yt-dlp httpx
```

Wait ~1-2 minutes for everything to install.

---

## STEP 7 — Run the Backend

In the same VS Code terminal:
```
uvicorn main:app --reload --port 8000
```

You should see:
```
INFO:     Uvicorn running on http://127.0.0.1:8000
INFO:     Application startup complete.
```

✅ Backend is running! **Keep this terminal open.**

---

## STEP 8 — Open a Second Terminal for Other Commands

Click the **+** icon in the terminal panel (top right of terminal).
Now you have 2 terminals:
- **Terminal 1** → backend running
- **Terminal 2** → free for other commands

---

## STEP 9 — Open Frontend with Live Server

1. Click `index.html` in the sidebar to open it
2. Right-click anywhere in the file
3. Click **"Open with Live Server"**
4. Browser opens automatically at `http://127.0.0.1:5500`

✅ Your website is live locally!

> Live Server uses port **5500** — that's fine.
> The frontend already points to `localhost:8000` for the backend separately.

---

## STEP 10 — Test the Website

1. Go to any YouTube video → copy the URL
2. Paste it into SnapDrop input box
3. Click **Get Video**
4. Choose a quality → click **Download**

---

## STEP 11 — (Optional) Debug with F5

Create a launch config so you can start the backend with one keypress.

In VS Code: press **`Ctrl + Shift + P`** → type **"Open launch.json"** → select Python.

Replace the contents with:
```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Run SnapDrop Backend",
      "type": "python",
      "request": "launch",
      "module": "uvicorn",
      "args": ["main:app", "--reload", "--port", "8000"],
      "jinja": true,
      "justMyCode": true
    }
  ]
}
```

Now press **F5** to start the backend anytime — no terminal command needed.

---

## Troubleshooting

**"Cannot reach server" error in browser:**
- Check Terminal 1 — backend must be running
- Confirm `API_BASE = 'http://localhost:8000'` in index.html

**"yt-dlp DownloadError":**
- In Terminal 2 run: `pip install -U yt-dlp`
- YouTube updates frequently — always keep yt-dlp updated

**"FFmpeg not found":**
- Re-check PATH setup in Step 4
- Restart VS Code after editing PATH

**Live Server not working:**
- Make sure the **Live Server extension** is installed
- Right-click inside the HTML file (not the sidebar)

**Port already in use:**
```
uvicorn main:app --reload --port 8001
```
Then in index.html change: `const API_BASE = 'http://localhost:8001'`

---
---

# PART 2 — DEPLOY TO LIVE SERVER

---

## What You Need

| Item | Cost | Where |
|------|------|-------|
| VPS Server | $5–6/month | DigitalOcean or Hetzner |
| Domain Name | ~$10/year | Namecheap or GoDaddy |
| Frontend Host | FREE | Netlify |

---

## STEP 1 — Get a VPS

**Recommended: DigitalOcean**
1. Sign up at https://digitalocean.com
2. Create a **Droplet**:
   - OS: **Ubuntu 22.04 LTS**
   - Plan: **Basic $6/month** (1GB RAM)
   - Region: closest to your users
3. Note your server IP (e.g. `167.99.100.200`)

---

## STEP 2 — Connect to Server via VS Code SSH

VS Code can connect directly to your server — no PuTTY needed!

1. Install extension: **Remote - SSH** (by Microsoft)
2. Press `Ctrl + Shift + P` → type **"Remote-SSH: Connect to Host"**
3. Click **"Add New SSH Host"**
4. Type: `ssh root@167.99.100.200`
5. Press Enter → select config file → press Enter
6. Click **"Connect"** → enter your server password
7. VS Code reopens connected to your server ✅

Now your VS Code terminal runs commands **on the server directly**.

---

## STEP 3 — Setup the Server

In VS Code terminal (now connected to server):
```bash
apt update && apt upgrade -y
apt install python3 python3-pip ffmpeg nginx git -y

# Verify
python3 --version
ffmpeg -version
```

---

## STEP 4 — Upload Files from VS Code

With Remote-SSH connected, you can drag & drop files directly!

1. In VS Code Explorer panel → right-click → **Upload**
2. Or use VS Code terminal:

```bash
mkdir /root/snapdrop
```

Then in a **local** terminal (open new window: `Ctrl+Shift+~`):
```
scp C:\snapdrop\main.py root@167.99.100.200:/root/snapdrop/
```

---

## STEP 5 — Install Python Libraries on Server

In VS Code terminal (server):
```bash
cd /root/snapdrop
pip3 install fastapi uvicorn yt-dlp httpx gunicorn
```

---

## STEP 6 — Run Backend as a Service

```bash
nano /etc/systemd/system/snapdrop.service
```

Paste this:
```ini
[Unit]
Description=SnapDrop Backend
After=network.target

[Service]
User=root
WorkingDirectory=/root/snapdrop
ExecStart=/usr/local/bin/gunicorn main:app -w 2 -k uvicorn.workers.UvicornWorker --bind 127.0.0.1:8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
systemctl daemon-reload
systemctl enable snapdrop
systemctl start snapdrop
systemctl status snapdrop
```
Should show: `active (running)` ✅

---

## STEP 7 — Setup Nginx

```bash
nano /etc/nginx/sites-available/snapdrop
```

Paste:
```nginx
server {
    listen 80;
    server_name api.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_buffering off;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
```

Enable:
```bash
ln -s /etc/nginx/sites-available/snapdrop /etc/nginx/sites-enabled/
nginx -t
systemctl restart nginx
```

---

## STEP 8 — Point Domain to Server

At your domain registrar (Namecheap / GoDaddy) → DNS settings:

| Type | Host | Value |
|------|------|-------|
| A | `api` | `167.99.100.200` |
| A | `@` | `167.99.100.200` |

Wait 5–30 minutes for DNS to propagate.

---

## STEP 9 — Add Free HTTPS

```bash
apt install certbot python3-certbot-nginx -y
certbot --nginx -d api.yourdomain.com
```

Follow prompts. SSL auto-renews every 90 days.

Backend now live at: `https://api.yourdomain.com` ✅

---

## STEP 10 — Update & Deploy Frontend

Open `index.html` in VS Code locally. Change one line:
```js
// BEFORE (local):
const API_BASE = 'http://localhost:8000';

// AFTER (live):
const API_BASE = 'https://api.yourdomain.com';
```

**Deploy to Netlify:**
1. Go to https://netlify.com → sign up
2. Drag and drop `index.html` onto the Netlify dashboard
3. Get your live URL: `https://snapdrop-abc123.netlify.app`
4. Optional: add custom domain in Netlify settings

---

## STEP 11 — Auto-Update yt-dlp on Server

```bash
crontab -e
```

Add this line at the bottom:
```
0 3 * * * pip3 install -U yt-dlp
```

This updates yt-dlp every night at 3 AM automatically.

---

## Final Checklist

**Local:**
- [ ] VS Code installed with 5 extensions
- [ ] Python installed with PATH checked
- [ ] FFmpeg installed and in PATH
- [ ] Project folder opened in VS Code
- [ ] `pip install fastapi uvicorn yt-dlp httpx` done
- [ ] Backend running in Terminal 1
- [ ] Frontend open via Live Server
- [ ] Test download works ✅

**Production:**
- [ ] VPS created (Ubuntu 22.04)
- [ ] Remote-SSH extension connected to server
- [ ] Files uploaded to `/root/snapdrop`
- [ ] systemd service running
- [ ] Nginx configured
- [ ] Domain DNS pointed to server
- [ ] SSL certificate installed
- [ ] `index.html` updated with live API_BASE
- [ ] Frontend deployed to Netlify
- [ ] yt-dlp auto-update cron set ✅

---

## Architecture Summary

```
LOCAL (VS Code)                  PRODUCTION
────────────────                 ──────────────────────────
index.html                       Netlify (free)
  └─ Live Server :5500             └─ yourdomain.com

main.py                          DigitalOcean VPS $6/mo
  └─ Terminal 1 :8000              └─ api.yourdomain.com (HTTPS)
                                     └─ Nginx → Gunicorn → FastAPI
```
