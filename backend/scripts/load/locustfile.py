"""Locust load test for CDAP.

Usage:
    pip install locust
    locust -f scripts/load/locustfile.py --host=http://localhost:8000

Run against a staging environment to measure p95 latency at 50 concurrent users
(per SRS §14.1). Do NOT run against production.
"""

import random
import string

from locust import HttpUser, between, task


def _rand(n: int = 8) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


class CDAPUser(HttpUser):
    wait_time = between(1, 3)
    host = "http://localhost:8000"

    def on_start(self):
        # Register + verify + login using test OTP capture
        self.email = f"load+{_rand(12)}@example.com"
        self.password = "LoadTestP@ssw0rd!"
        reg = self.client.post("/api/v1/auth/register", json={
            "email": self.email, "full_name": "Load User", "password": self.password,
        })
        if reg.status_code == 201:
            otp = reg.json().get("test_otp")
            if otp:
                self.client.post("/api/v1/auth/verify-email", json={"email": self.email, "otp": otp})
        login = self.client.post("/api/v1/auth/login", json={
            "email": self.email, "password": self.password,
        })
        if login.status_code == 200:
            self.token = login.json()["access_token"]
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            self.token = None
            self.headers = {}

        # Create an org
        slug = f"load-{_rand(8)}"
        r = self.client.post("/api/v1/organizations", headers=self.headers,
                             json={"name": f"Load Org {slug}", "slug": slug})
        if r.status_code == 201:
            self.org_id = r.json()["id"]
        else:
            self.org_id = None

    def _require_org(self) -> bool:
        return bool(self.org_id and self.token)

    @task(3)
    def list_decisions(self):
        if not self._require_org():
            return
        self.client.get(f"/api/v1/organizations/{self.org_id}/decisions?limit=20",
                        headers=self.headers, name="/decisions [list]")

    @task(2)
    def create_decision(self):
        if not self._require_org():
            return
        self.client.post(
            f"/api/v1/organizations/{self.org_id}/decisions",
            headers=self.headers,
            json={
                "title": f"Load decision {_rand()}",
                "context_md": "Load test context " + "x" * 200,
                "options_md": "Option A\nOption B",
                "decision_md": "Decided",
                "consequences_md": "Some consequences",
                "impact": random.choice(["low", "medium", "high"]),
            },
            name="/decisions [create]",
        )

    @task(2)
    def search(self):
        if not self._require_org():
            return
        term = random.choice(["load", "context", "decision", "test"])
        self.client.get(
            f"/api/v1/organizations/{self.org_id}/search?q={term}",
            headers=self.headers, name="/search",
        )

    @task(1)
    def get_me(self):
        if not self.token:
            return
        self.client.get("/api/v1/auth/me", headers=self.headers, name="/auth/me")