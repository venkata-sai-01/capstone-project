"""Read-only load test for a locally running simulator."""

from locust import HttpUser, between, task


class DashboardUser(HttpUser):
    host = "http://127.0.0.1:8000"
    wait_time = between(1, 3)

    @task
    def check_overview(self):
        self.client.get("/api/v1/system/overview")

    @task
    def health(self):
        self.client.get("/api/health")
