# Traffic safety 0.2.0

## Local setup

Run these commands in PowerShell at the repository root with Python 3.11 or newer. Use a private machine and authorized footage. Keep the server on loopback.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python scripts/configure_api_access.py
python -m src.services.accounts reviewer operator
python -m src.main --source synthetic_sim
```

Open [the dashboard](http://127.0.0.1:8080) and choose **Sign in**. Use the password you entered in the terminal. Skip token configuration if the project already has valid shared credentials. Repeating account setup for an existing username resets its password and invalidates its sessions. The role options are `viewer`, `operator` and `admin`. Passwords use scrypt with a per-user salt. Sessions expire after one hour. The login limit is ten requests per minute per client IP. Other API requests share a 900 per minute limit per IP in each process.

The token field still accepts the original viewer and operator tokens. Signing out clears them from the page. Rotate shared tokens in the local configuration to invalidate them. Only an individual admin session can read `/api/admin/audit`. The audit records protected changes and evidence requests by actor, time, route and status. It cannot distinguish people sharing a token. Direct Streamlit actions are outside the HTTP audit.

Use the original `/api/` paths or `/api/v1/` aliases. `/api/performance` reports process memory, host CPU use, inference device and the 95th percentile of recent request durations. `/api/challans/delivery` reports delivery counts. The offline demo queue only processes records locally. Approved demo citations use synthetic registration details and stay in the sandbox. The separate gateway adapter requires a matching challan number and receipt ID before confirming delivery. It persists attempts, isolates destinations, sends an idempotency key and retries transient errors up to three attempts. A provider must honor the key to prevent repeated delivery. Check uncertain outcomes manually. No live service has been validated.

## Models and data

The [pilot comparison](../reports/weather/comparison.json) includes 128 test images. Full-frame predictions used confidence 0.25 and same-class IoU at least 0.50. We trained a candidate for two CPU epochs with image size 320, batch size 8, ten frozen layers and seed 42. The 256 training images produced 512 synthetic variants. These variants simulate reduced illumination and rain. They add no independent scenes. The 48 validation and 128 test frames were kept separate.

| Category | Original recall | Candidate recall | Original precision | Candidate precision |
|---|---:|---:|---:|---:|
| Autorickshaw | 7.5% | 15.1% | 34.8% | 42.1% |
| Car | 43.1% | 46.8% | 74.5% | 71.4% |
| Motorcycle | 31.1% | 31.4% | 71.1% | 70.8% |

The original 10.2% figure used [192 other evaluation frames](../reports/idd-road-vehicles/README.md). Avoid comparing that number directly to this pilot. The candidate still missed 90 of 106 autorickshaws. [Specialist fusion](../reports/fusion.json) raised recall to 17.9% at 29.2% precision with the original checkpoint. To reproduce that comparison, run `python -m scripts.check_fusion` with the local specialist ONNX model installed. The detector wrapper applies its own suppression and integer box conversion. Enable fusion for an IDD model with `TRAFFIC_RICKSHAW_FUSION=1`. The baseline remains available.

Use the following commands with the local pilot dataset and trusted checkpoints. Model selections take effect at startup. An explicit `--model` overrides the registry. The registry verifies the saved checksum before loading. The candidate, registry and generated training files remain local.

```powershell
python -m scripts.prepare_weather
python -m scripts.models --activate runs/detect/runs/weather-candidates/v1/weights/best.pt
python -m src.main --source synthetic_sim
# Stop the server before restarting with the previous selection.
python -m scripts.models --rollback
```

For new training use `python -m scripts.train_yolo_vehicles --help`. To repeat this experiment with a new output name, run the following in the project environment.

```python
from ultralytics import YOLO
YOLO("assets/models/idd-road-vehicles-yolo26n.pt").train(
    data="runs/weather-data/data.yaml", project="runs/weather-candidates",
    name="v1", epochs=2, freeze=10, imgsz=320, batch=8, device="cpu",
    workers=0, plots=False, amp=False, seed=42)
```

Camera OCR uses local models installed by `scripts/install_road_models.py`. A repeated label requires overlap in successive samples on the same source. Review the image before relying on a reading. Detection scores, simulated plates, belt and helmet flags and trajectory overlap are advisory. Validate camera distance and gate positions again after a source change.

## Optional settings

Set these in the ignored `.env` and restart the application. No automatic deletion runs by default.

| Setting | Purpose |
|---|---|
| `TRAFFIC_DEVICE=cpu` | Force CPU inference. Automatic mode checks CUDA availability. |
| `TRAFFIC_EVIDENCE_KEY` | A Fernet key for newly recorded operator case photos and replay clips. Generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and keep a private recovery copy. |
| `TRAFFIC_RETENTION_DAYS=30` | Removes rejected-case media and sampled counts older than 30 days. Pending and approved media are preserved. |
| `TRAFFIC_DAILY_BACKUP=1` | Create a verified backup once daily while the server runs. Monitor disk usage. |
| `TRAFFIC_LOCATIONS={"North":[16.51,80.64]}` | Map links for configured camera names. Opening a link shares the selected coordinates with OpenStreetMap. |
| `TRAFFIC_PARKING_BAYS={"A1":[200,240,400,500]}` | Estimate occupancy from vehicle bottom centres in a fixed 1280 × 720 view. Reconfigure when moving cameras. |
| `PILOT_OLLAMA_MODEL=llama3.2:1b` | Let a locally running Ollama model select daily highlights from measured facts. Totals remain available offline. |
| `DEMO_EXCESS_KMH=30` | Demo threshold for the additional overspeed amount. |

Encryption is opt-in. Existing media, uploads, operator corrections, exported snapshots, reports and database backups need separate storage protection. Losing the evidence key makes encrypted records unreadable. Voice control requires browser support and permission. Only start listening if you accept the browser's speech service. English commands open analytics, notifications and case review.

The insights panel shows repeated observations, not unique vehicles. Its forecast weights the last three samples at 70% and earlier samples at 30%. It needs six recent samples. Treat this as a short-term density estimate. No camera or congestion forecast has been validated for public safety decisions.

## Maintenance and tests

```powershell
python -m scripts.maintenance backup
python -m scripts.maintenance verify
python -m alembic current
python -m alembic upgrade head
python -m coverage run --source=src -m pytest -q
python -m coverage report --fail-under=85
python -m pytest tests/playwright_dashboard.py -q
python -m scripts.load_check
python -m locust -f scripts/locustfile.py
```

Use PostgreSQL verification and Alembic after initializing a PostgreSQL deployment. Verification compares source keys in four legacy SQLite tables. It does not compare every value or the CSV export. The backup command restores each SQLite copy into a temporary directory and checks integrity. It reads the PostgreSQL archive through pg_restore without altering the running database. A complete PostgreSQL recovery drill still needs a disposable destination. Protect the ignored backups folder.

Set `TEST_ROAD_MODELS=1` for real local model inference with generated camera footage. Browser tests use Edge by default and intercept API calls. For Chromium, run `python -m playwright install chromium` and set `PW_CHANNEL=chromium`. Use `PW_HEADED=1` to watch the tests. The load check uses a temporary loopback port and excludes camera startup.

If camera results are missing, check the model files, source permissions and camera status. For missing account access, verify the API address and sign in again. If the model checksum changes, use a trusted explicit checkpoint or roll back. When an optional native tool is blocked, leave machine policy intact and use CI for that check.
