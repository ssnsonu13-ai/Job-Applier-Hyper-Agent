# Start Hyper Agent

This app has one private workspace. Use the **desktop** method to try it on your own computer. Use **Docker** on a private, always-on host to reach the same workspace from a phone. Each installation starts with an empty database.

## Desktop setup

1. Install [Python 3.12](https://www.python.org/downloads/) with pip. Python 3.11 or newer is required. On Windows include the Python launcher and add Python to PATH. On Debian or Ubuntu install the matching `python3-venv` and `fonts-dejavu-core` packages.
2. Extract the package to a private folder where you can save files. In a repository checkout open the **product** folder.
3. Use the launcher for your computer.

| Computer | Start |
|---|---|
| Windows | Double-click **Start-Windows.cmd**. Alternatively run `py -3 serve.py --bootstrap` in this folder. |
| macOS | Double-click **Start-Mac.command**. If the downloaded file has lost its executable bit, run `sh start.sh` in Terminal. |
| Linux | Open a terminal in this folder and run `sh start.sh`. |

4. The first launch creates a local Python environment in `.venv` and downloads dependencies. When the server is ready, the browser opens [the private workspace](http://127.0.0.1:8000/). Copy the temporary password from the terminal into the sign-in page. Keep that window open and the password private.
5. Add one role or import your tracker. If you have the full repository, the app can read the original seed CSV when you choose to import it. The standalone package and Docker image exclude those private files.
6. To stop, press **Ctrl+C** in the terminal. Restart with the same launcher. Each restart signs out devices and normally generates a fresh password. Your data stays on disk.

The launcher binds only to this computer. A scan can run while the server is up and the computer is awake. Closing the browser leaves the server running. Closing the terminal stops it. No other scheduler or automation account is changed.

For a different local port or a headless session, use `python3 serve.py --bootstrap --no-browser --port 8050` and open `http://127.0.0.1:8050/`. With dependencies already installed in your own environment, omit `--bootstrap`.

## Private settings

Desktop launchers read variables inherited from your shell. Docker Compose reads a separate `.env` file. Never commit the file or place credentials in browser code. Keep your server, backups, logs and exports private.

| Variable | Purpose |
|---|---|
| `HYPER_PASSWORD` | Optional on desktop. Required for Compose. Use a unique, randomly generated passphrase of 20 or more characters. The app requires 14 to 512 characters. |
| `HYPER_DATA` | Directory containing `agent.sqlite3`. Desktop defaults to `product/var`. Compose uses a persistent volume. |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Optional. Set both on the server only to enable user-requested OpenAI draft generation. Choose a model available to your API project that supports structured output. Keep the fields empty for local drafting. |
| `HYPER_PORT` | Compose host port, default 8000. Desktop uses the `--port` argument. |
| `HYPER_TRUSTED_PROXY` | Compose only. Set to the exact source IP of a trusted reverse proxy as the container sees it. Defaults to 127.0.0.1. |

Local drafting works without a key. An AI request sends role text and selected résumé content to OpenAI and may incur API charges. Avoid putting private details in the résumé body. Always check the generated documents before sharing.

## Docker on a private host

Use Docker Engine 28 or newer with Compose v2. Earlier Docker versions can [expose loopback-published ports to other devices on the same network](https://docs.docker.com/engine/network/port-publishing/). Work in the folder containing `compose.yaml`. Keep the Compose project name stable so upgrades reuse the same volume.

1. Copy `example.env` to `.env`. Set `HYPER_PASSWORD` to a new private password, ideally from a password manager. Use single quotes around the value if it includes a dollar sign. On Unix, restrict the file with `chmod 600 .env`.
2. Run the following commands.

```sh
docker compose up -d --build
docker compose ps
docker compose logs --tail 30 web
```

3. Check `http://127.0.0.1:8000/health` on that computer for a true result. Open the workspace and sign in. Verify that an unsigned request to `/api/state` returns HTTP 401.
4. To stop and restart without changing the image, run `docker compose stop` and `docker compose start`. To rotate a password, update `.env` and run `docker compose up -d --force-recreate`. The new process invalidates previous sessions.

See the [Uvicorn server settings](https://uvicorn.dev/settings/), [Compose environment variables](https://docs.docker.com/reference/compose-file/interpolation/) and [Compose copy command](https://docs.docker.com/reference/cli/docker/compose/cp/) for configuration details.

Keep one server process and a single replica. This version uses one SQLite database, process-local sessions and an in-process timer. The image runs as user 10001 with a read-only application folder, a writable data volume and a temporary directory.

## Use the phone and desktop together

Keep the private app behind HTTPS. A phone's `127.0.0.1` address points back to that phone. Use only the app's dedicated hostname as the server address. Never serve the repository directory.

1. Start Compose on a host you control. Leave the published port bound to loopback. Put the host and your devices on a private network or VPN and limit incoming HTTPS to your devices.
2. Set up a dedicated name, such as `jobs.example.com`, that resolves to the host on that network. Configure your HTTPS reverse proxy on the same host with a valid certificate trusted by your devices. Forward the entire site to `http://127.0.0.1:8000`. Preserve the host and overwrite the forwarded protocol and address headers. Allow uploads up to 6 MB and long enough read timeouts for scans.
3. In `.env`, set `HYPER_TRUSTED_PROXY` to the exact source IP of this proxy as seen inside the container. On a Linux Docker bridge this is commonly its gateway. Inspect it with `docker network inspect hyper-agent_default --format '{{(index .IPAM.Config 0).Gateway}}'` and verify against the host configuration. Avoid wildcard trust. Recreate the web container after changing the setting.
4. On the phone, open the HTTPS address. Verify the certificate and test sign-in, a sample role and an export. Check the same role from the desktop by opening that address and refreshing. Sign in separately on each device.
5. Use the browser's **Install app** or **Add to Home Screen** option where available. For native clients, follow [Android and iOS build instructions](../mobile/README.md). The app needs a connection to your server for private records and updates.

Example Nginx location **inside an existing private TLS virtual host** with a matching hostname and certificate. Keep access logs private. Configure the firewall and certificate separately.

```nginx
location / {
    client_max_body_size 6m;
    proxy_read_timeout 180s;
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
}
```

If sign-in reports that HTTPS is required even with a valid certificate, check the forwarded protocol and the trusted address. Do not disable certificate checks.

## Back up, move or upgrade

The database holds résumé text, application records and saved drafts. It is an ordinary SQLite file. Store it on an encrypted disk under your own account with restricted access. Keep backups outside the repository. An Excel export is useful for reporting but cannot restore the whole workspace.

**Desktop.** Stop the server. Copy the entire `var` directory or your custom data directory to a safe location. To move the app, copy that directory to the matching location in the new installation before launching. Do not move `.venv`. Run the launcher again to recreate it.

**Compose.** Stop the app before taking a backup. Choose an empty private folder, then adjust the example paths below.

```sh
docker compose stop web
docker compose cp web:/var/lib/hyper-agent/. /path/to/private/backup/
docker compose start web
```

For recovery, stop the destination server, keep a separate copy of its existing data and restore the saved database directory to the persistent volume with owner UID and GID 10001. Restore to a **new empty volume** if possible. Restart, sign in and check several jobs and a saved draft before removing any backup. Avoid commands that remove your data volume.

**Upgrade.** Back up first. Update your checkout or extract the new package separately. Start the desktop launcher or rerun `docker compose up -d --build`. Test login and export. To roll back, stop the new process and restore both the previous app version and its matching backup.

## Quick fixes

- **Python cannot be found.** Reopen the terminal after installing Python. Check `py -3 --version` on Windows or `python3 --version` elsewhere.
- **Dependency installation fails.** Check internet access and the Python version. A failed installation leaves your database intact. For a damaged environment, stop the app, rename only `.venv` and start again.
- **Port in use.** Stop the earlier server or choose a different port.
- **Password forgotten.** Restart the desktop launcher to generate a new password, or set a new `HYPER_PASSWORD` and restart. Protect access to your computer and server.
- **No scheduled results.** Confirm the schedule is enabled, the host was awake at the configured India time and the board settings are correct. Check the latest source report. Missed slots do not run retroactively.
