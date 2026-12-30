# Deploying Smart Parking App on Render

This repository includes a single-service Docker Blueprint (`render.yaml` + `Dockerfile.render`) that builds the React/Vite SPA and serves both the frontend and `/api/*` from the same HTTPS origin on Render (ensuring `HttpOnly; SameSite=Lax; Secure` session cookies work cleanly with zero CORS issues).

## Quick Deploy (Blueprint — 2 Minutes)

1. Go to [https://dashboard.render.com](https://dashboard.render.com).
2. Click **New +** → **Blueprint**.
3. Connect your GitHub account and select **`Herenyew/smart_parking_system`**.
4. Render automatically detects `render.yaml`. Click **Apply**.
5. Wait for the Docker build to finish (~2–3 minutes). Your app will be live at `https://smart-parking-app.onrender.com` (or your assigned `*.onrender.com` URL).

> **Automatic Origin & Host Configuration:** `server/config/settings.py` automatically reads Render's built-in `RENDER_EXTERNAL_URL` environment variable when `APP_ORIGIN` is not explicitly set, so `TRUSTED_HOSTS` and `Origin` checks work automatically on first deploy.

## Free Tier vs. Production Mode

### Default (`render.yaml` — Free Tier Live Demo)
- Uses `APP_ENV=development`, `COOKIE_SECURE=true`, `DATABASE_PATH=/tmp/parking.db`.
- Automatically seeds 8 simulated parking lots and enables public user registration (`@uaeu.ac.ae` emails).
- **Note:** Render's Free Tier uses an ephemeral filesystem; SQLite data resets when the service spins down or redeploys.

### Strict Operator Production Mode (Starter Plan + Persistent Disk)
1. Upgrade the service plan to **Starter** (or higher) and attach a **Persistent Disk** mounted at `/data`.
2. Update environment variables in the Render Dashboard:
   - `APP_ENV=production`
   - `COOKIE_SECURE=true`
   - `DATABASE_PATH=/data/parking.db`
   - `APP_ORIGIN=https://<your-domain-or-onrender-url>` (optional if using default Render URL)
3. Open the Render **Shell** tab and initialize the production database & operator inventory per `server/OPERATIONS.md`:
   ```bash
   python -m server.ops init --production
   python -m server.ops import-inventory /path/to/inventory.json --operator-authorized
   python -m server.ops create-user /path/to/profile.json --identity-verified
   ```
