"""Bounded, isolated image smoke test; no production data, DNS, or ACME required.

Build the images first, then run: python3 deploy/smoke_podman.py
Only loopback ports 18080/18443 are published. TLS verification is disabled solely
for this test's ephemeral internal CA. All test containers/volumes/networks are
removed in finally; existing images and unrelated workloads are left untouched.
"""

import argparse
import http.client
import ipaddress
import json
import re
import socket
import ssl
import subprocess
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path


class LocalHTTPS(http.client.HTTPSConnection):
    def __init__(
        self, host: str, port: int, *, timeout: float, context: ssl.SSLContext
    ):
        super().__init__(host, port, timeout=timeout, context=context)
        self.smoke_context = context

    def connect(self):
        self.sock = self.smoke_context.wrap_socket(
            socket.create_connection(("127.0.0.1", self.port), timeout=self.timeout),
            server_hostname=self.host,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api-image", default="localhost/smart-parking-api:agent-smoke"
    )
    parser.add_argument(
        "--frontend-image", default="localhost/smart-parking-frontend:agent-smoke"
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Also run installed Playwright Chromium against the built UI and local test TLS",
    )
    args = parser.parse_args()
    prefix = "parking-smoke-" + uuid.uuid4().hex[:12]
    network = prefix + "-net"
    api, frontend = prefix + "-api", prefix + "-frontend"
    volumes = [prefix + suffix for suffix in ("-db", "-tls", "-config")]
    containers_created, volumes_created = [], []
    network_created = False
    origin = "https://parking.example.com:18443"
    env = [
        "--env",
        "APP_ENV=production",
        "--env",
        "APP_ORIGIN=" + origin,
        "--env",
        "COOKIE_SECURE=true",
        "--env",
        "DATABASE_PATH=/data/parking.db",
        "--env",
        "TRUSTED_PROXY_CIDRS=172.30.84.2/32",
    ]
    limits = [
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m,mode=1777",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=128",
        "--memory=512m",
    ]

    def podman(*parts, source=None, timeout=45):
        result = subprocess.run(
            ["podman", *parts],
            input=source,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(f"podman {parts[0]} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def request(method, path, payload=None, headers=None):
        connection = LocalHTTPS(
            "parking.example.com",
            18443,
            timeout=5,
            context=ssl._create_unverified_context(),
        )
        body = json.dumps(payload) if payload is not None else None
        outgoing = dict(headers or {})
        if body is not None:
            outgoing["Content-Type"] = "application/json"
        try:
            connection.request(method, path, body=body, headers=outgoing)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def require(condition, label):
        if not condition:
            raise AssertionError(label)
        print("PASS:", label, flush=True)

    def execute_python(code):
        return podman("exec", "-i", api, "python", "-", source=code)

    try:
        for port in (18080, 18443):
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", port))
        # Refuse to overlap any existing Podman network; never delete/reuse one.
        for name in podman("network", "ls", "--format", "{{.Name}}").splitlines():
            for item in json.loads(podman("network", "inspect", name)):
                for subnet in item.get("subnets", []):
                    existing = ipaddress.ip_network(subnet["subnet"])
                    if existing.version == 4 and existing.overlaps(
                        ipaddress.ip_network("172.30.84.0/29")
                    ):
                        raise RuntimeError(
                            "Smoke subnet overlaps an existing Podman network"
                        )
        podman("network", "create", "--internal", "--subnet", "172.30.84.0/29", network)
        network_created = True
        for volume in volumes:
            podman("volume", "create", volume)
            volumes_created.append(volume)

        provision = """
from server import ops
p = "/data/parking.db"
print(ops.init_database(p, production=True))
print(ops.import_inventory(p, {"version": 1, "lots": [{
    "id": 1, "name": "Synthetic smoke lot - not real parking", "lat": 0, "lng": 0,
    "category": "free", "zoneType": "parking-lot", "hourlyRate": 0, "serviceFee": 0,
    "spots": [{"id": "TEST-1", "type": "standard"}]
}]}, operator_authorized=True))
print(ops.create_user(p, {
    "fullName": "Synthetic Smoke Account", "studentId": "SMOKE-ONLY",
    "email": "synthetic-smoke-no-mail@uaeu.ac.ae", "phone": "TEST-ONLY", "vehiclePlate": "TEST-ONLY",
    "userType": "student", "gender": "female"
}, "Synthetic-only-password-123!", identity_verified=True))
"""
        provision_name = prefix + "-provision"
        containers_created.append(provision_name)
        podman(
            "run",
            "--rm",
            "--name",
            provision_name,
            "--network",
            "none",
            *limits,
            *env,
            "--volume",
            volumes[0] + ":/data",
            "-i",
            args.api_image,
            "python",
            "-",
            source=provision,
        )
        print(
            "PASS: nonroot volume initialization and synthetic ops provisioning",
            flush=True,
        )

        with tempfile.TemporaryDirectory(prefix=prefix) as temporary:
            config = Path(temporary) / "Caddyfile"
            production = Path(__file__).with_name("Caddyfile").read_text()
            config.write_text(
                production.replace(
                    "admin off", "admin off\n\tskip_install_trust", 1
                ).replace("{$APP_HOST} {", "{$APP_HOST} {\n\ttls internal", 1)
            )
            # Track names before creation so timeouts still trigger cleanup.
            # Reserve Caddy's fixed address first; API allocation stays dynamic.
            containers_created.append(frontend)
            podman(
                "run",
                "--detach",
                "--name",
                frontend,
                "--network",
                network,
                "--ip",
                "172.30.84.2",
                *limits,
                "--cap-add=NET_BIND_SERVICE",
                "--memory=256m",
                "--env",
                "APP_HOST=parking.example.com",
                "--publish",
                "127.0.0.1:18443:443",
                "--publish",
                "127.0.0.1:18080:80",
                "--volume",
                volumes[1] + ":/data",
                "--volume",
                volumes[2] + ":/config",
                "--volume",
                str(config) + ":/etc/caddy/Caddyfile:ro,Z",
                args.frontend_image,
            )
            containers_created.append(api)
            podman(
                "run",
                "--detach",
                "--name",
                api,
                "--network",
                network,
                "--network-alias",
                "api",
                *limits,
                *env,
                "--volume",
                volumes[0] + ":/data",
                args.api_image,
            )
            deadline = time.monotonic() + 45
            last = None
            while time.monotonic() < deadline:
                try:
                    last = request("GET", "/api/ready")
                    if last[0] == 200:
                        break
                except (OSError, http.client.HTTPException) as exc:
                    last = str(exc)
                time.sleep(1)
            else:
                raise RuntimeError(f"Readiness failed within 45 seconds: {last}")
            require(
                last[0] == 200, "HTTPS production API readiness through trusted proxy"
            )
            checks = """
import http.client, os
assert os.getuid() == 10001
try:
    open('/app/smoke-write-test', 'w')
except OSError:
    pass
else:
    raise AssertionError('Root filesystem writable')
c = http.client.HTTPConnection('127.0.0.1', 3001, timeout=3)
c.request('GET', '/api/ready', headers={'Host': 'parking.example.com'})
assert c.getresponse().status == 200
print('nonroot, read-only root, and loopback readiness without forwarded headers')
"""
            print("PASS:", execute_python(checks), flush=True)
            status, headers, body = request("GET", "/")
            require(status == 200 and b"<html" in body.lower(), "root HTML")
            require(
                "default-src 'self'" in headers.get("Content-Security-Policy", ""),
                "HTML CSP",
            )
            require(
                headers.get("Cache-Control") == "no-cache",
                "entry-point cache revalidation",
            )
            asset = re.search(rb'(/assets/[^"\s]+\.js)', body)
            if asset is None:
                raise AssertionError("Built hashed JavaScript reference is missing")
            status, headers, _ = request("GET", asset[1].decode())
            require(
                status == 200 and "immutable" in headers.get("Cache-Control", ""),
                "hashed asset immutable caching",
            )
            for path in ("/assets/missing-smoke.js", "/.env", "/src/main.tsx"):
                status, headers, body = request("GET", path)
                require(
                    status == 404
                    and b"<html" not in body.lower()
                    and "immutable" not in headers.get("Cache-Control", ""),
                    path + " real non-immutable 404",
                )
            status, headers, body = request("GET", "/api/not-a-route")
            require(
                status == 404
                and "application/json" in headers.get("Content-Type", "")
                and "error" in json.loads(body),
                "API 404 JSON, never SPA",
            )
            status, _, _ = request("POST", "/api/auth/register", {}, {"Origin": origin})
            require(status == 403, "production self-registration disabled")
            spoof = {
                "Origin": origin,
                "X-Real-IP": "198.51.100.77",
                "X-Forwarded-For": "203.0.113.88",
            }
            status, headers, body = request(
                "POST",
                "/api/auth/login",
                {
                    "email": "synthetic-smoke-no-mail@uaeu.ac.ae",
                    "password": "Synthetic-only-password-123!",
                },
                spoof,
            )
            require(status == 200, "approved synthetic account login with exact Origin")
            cookie = headers.get("Set-Cookie", "")
            require(
                "secure" in cookie.lower() and "httponly" in cookie.lower(),
                "Secure and HttpOnly session cookie",
            )
            authenticated = {
                "Origin": origin,
                "Cookie": cookie.split(";", 1)[0],
                "Idempotency-Key": "smoke-production-booking-0001",
            }
            booking = {
                "lotId": 1,
                "spotId": "TEST-1",
                "duration": 1,
                "vehicleType": "sedan",
                "startTime": datetime.fromtimestamp(
                    time.time() + 3600, UTC
                ).isoformat(),
            }
            first = request("POST", "/api/reservations", booking, authenticated)
            second = request("POST", "/api/reservations", booking, authenticated)
            require(
                first[0] == 201
                and second[0] == 201
                and json.loads(first[2]) == json.loads(second[2]),
                "free production booking and identical idempotency replay",
            )
            # Host port forwarding may SNAT loopback traffic to Caddy's own IP.
            # Two direct bridge clients prove distinct identities across the proxy.
            client_probe = """
import http.client, json, socket, ssl
class Client(http.client.HTTPSConnection):
    def connect(self):
        self.sock = self._context.wrap_socket(
            socket.create_connection(('172.30.84.2', 443), timeout=5),
            server_hostname='parking.example.com')
c = Client('parking.example.com', timeout=5, context=ssl._create_unverified_context())
c.request('POST', '/api/auth/login', json.dumps({
    'email': 'synthetic-smoke-no-mail@uaeu.ac.ae', 'password': 'wrong-synthetic-password'
}), headers={'Host': 'parking.example.com:18443', 'Origin': 'https://parking.example.com:18443',
             'Content-Type': 'application/json', 'X-Real-IP': 'malformed-spoof',
             'X-Forwarded-For': '203.0.113.88'})
r = c.getresponse()
assert r.status == 401, (r.status, r.read())
c.close()
"""
            for address in ("172.30.84.4", "172.30.84.5"):
                client_name = prefix + "-client-" + address.rsplit(".", 1)[1]
                containers_created.append(client_name)
                podman(
                    "run",
                    "--rm",
                    "--name",
                    client_name,
                    "--network",
                    network,
                    "--ip",
                    address,
                    *limits,
                    "-i",
                    args.api_image,
                    "python",
                    "-",
                    source=client_probe,
                )
            inspect = """
import json, sqlite3
with sqlite3.connect('/data/parking.db') as db:
    addresses = [r[0] for r in db.execute('SELECT DISTINCT ip FROM rate_limit_attempts')]
    assert addresses and '198.51.100.77' not in addresses and '203.0.113.88' not in addresses
    assert 'malformed-spoof' not in addresses
    assert {'172.30.84.4', '172.30.84.5'} <= set(addresses)
    assert db.execute('SELECT COUNT(*) FROM reservations').fetchone()[0] == 1
    assert db.execute('SELECT COUNT(*) FROM idempotency_keys').fetchone()[0] == 1
    print(json.dumps({'observedRateLimitAddresses': addresses, 'reservations': 1, 'idempotencyKeys': 1}))
"""
            print(
                "PASS: spoofed client-IP headers overwritten;",
                execute_python(inspect),
                flush=True,
            )
            status, _, _ = request(
                "POST", "/api/auth/login", {"padding": "x" * 17000}, {"Origin": origin}
            )
            require(status == 413, "oversized API body rejected")
            for container, port in ((api, "3001"), (frontend, "8080")):
                info = json.loads(podman("inspect", container))[0]
                bindings = info["HostConfig"].get("PortBindings") or {}
                require(
                    not any(key.startswith(port + "/") for key in bindings),
                    f"{port} not published for {container}",
                )
            require(
                podman(
                    "exec",
                    frontend,
                    "wget",
                    "-q",
                    "-O",
                    "-",
                    "http://127.0.0.1:8080/healthz",
                )
                == "ok",
                "Caddy loopback liveness",
            )
            if args.browser:
                subprocess.run(
                    ["node", str(Path(__file__).with_name("browser-smoke.mjs"))],
                    cwd=Path(__file__).resolve().parent.parent,
                    timeout=90,
                    check=True,
                )
            podman("stop", "--time", "10", api)
            status, _, _ = request(
                "GET",
                "/api/synthetic-private-marker?token=synthetic-private-marker",
                headers={"X-Smoke-Private": "synthetic-private-marker"},
            )
            require(status == 502, "stopped upstream produces a real proxy failure")
            for container in (api, frontend):
                logged = subprocess.run(
                    ["podman", "logs", "--tail", "100", container],
                    text=True,
                    capture_output=True,
                    timeout=10,
                    check=True,
                )
                text = logged.stdout + logged.stderr
                require(
                    "synthetic-private-marker" not in text
                    and "Control server error" not in text,
                    f"no raw request marker or control-socket failure in {container} logs",
                )
                if container == frontend:
                    require(
                        '"logger":"http.log.error"' in text
                        and '"request":' not in text,
                        "Caddy proxy-error diagnostics retained without structured request data",
                    )
            print(
                "PASS: isolated local image smoke completed; not a live production qualification",
                flush=True,
            )
    except Exception:
        for container in containers_created:
            logs = subprocess.run(
                ["podman", "logs", "--tail", "25", container],
                text=True,
                capture_output=True,
                timeout=10,
                check=False,
            )
            print(
                f"Diagnostic logs for {container}:\n{logs.stdout}{logs.stderr}",
                flush=True,
            )
        raise
    finally:
        failures = []

        def cleanup(resource, *command):
            try:
                result = subprocess.run(
                    ["podman", *command],
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
                if result.returncode:
                    failures.append(resource + ": " + result.stderr.strip())
            except (OSError, subprocess.TimeoutExpired) as exc:
                failures.append(resource + ": " + str(exc))

        for container in reversed(containers_created):
            cleanup(container, "rm", "--ignore", "--force", "--time", "5", container)
        for volume in reversed(volumes_created):
            cleanup(volume, "volume", "rm", volume)
        if network_created:
            cleanup(network, "network", "rm", network)
        if failures:
            raise RuntimeError("Cleanup needs attention: " + "; ".join(failures))
        print(
            "CLEANUP: all created smoke containers, volumes, network, and temporary fixtures removed",
            flush=True,
        )


if __name__ == "__main__":
    main()
