# Traffic safety system

[![Backend coverage gate](https://img.shields.io/badge/backend%20coverage%20gate-85%25-136c64)](.github/workflows/ci.yml) [Release 0.2.0 and setup](docs/release.md) · [Architecture](ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md)

![Local dashboard using synthetic data](docs/dashboard.png)

## Camera modes and evaluation

The primary camera uses **Fast mode** for a live feed and **Detailed mode** for recorded files. Use the Fast mode button to override this for the session. Set `TRAFFIC_FAST=1` or `0` to start in a fixed mode, or use `auto` for source-based selection.

* Fast mode runs a single 640-pixel pass. Use it when keeping up with movement matters most. Small and distant vehicles are easier to miss.
* Detailed mode uses a 1280-pixel pass for general PyTorch models in well-lit scenes. Dim scenes use contrast correction and overlapping crops. Fixed-size ONNX and specialist models retain the crop path. Select this mode for night review.
* The default confidence cutoff is 25%. Vehicles below 40% remain visible and counted but do not contribute new speed observations or incident boxes. A lower cutoff can introduce false detections. Review all flags visually.
* [Measured results and reproduction steps](reports/general/README.md) cover the current general model. The older IDD experiments below use different weights.

New dashboard videos use the reserved filename prefix `traffic-` and expire seven days after upload by default. Set `TRAFFIC_VIDEO_RETENTION_DAYS` to a positive whole number or use `0` to disable cleanup. The server checks at startup and every 30 minutes. It skips the active input, configured secondary camera files, symlinks, older unprefixed uploads and manually named footage. Invalid camera configuration pauses expiry. Evidence, appeals, correction images and backups have separate storage and are outside this cleanup.

## Junction cameras and plate recognition

For a fresh checkout, install the project dependencies and four additional model files, then start the local dashboard.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/install_road_models.py
.\.venv\Scripts\python.exe -m src.main --source synthetic_sim
```

Open [the dashboard](http://127.0.0.1:8080), connect with the operator token, upload an authorized traffic video and expand **Junction cameras & plate recognition**. If you have no tokens yet, run `scripts/configure_api_access.py` with the same Python interpreter before starting the server. Simulated vehicles are excluded from this panel. The primary stream, simulated plate records and citation workflow remain separate.

For more feeds, add a single line to your local `.env` and restart. Use distinct names and sources. Replace the example addresses with cameras or files you control. Use forward slashes in Windows paths.

```dotenv
ROAD_CAMERAS=[{"name":"North gate","source":1,"driver_side":"left"},{"name":"East junction","source":"rtsp://camera.local/live"},{"name":"Test clip","source":"uploads/videos/test.mp4"}]
```

Up to seven extra sources can be configured beside the primary feed. Each has an independent reader. One CPU worker analyzes the newest frames in turn. The panel refreshes every two seconds and shows the sample age. Actual inference speed depends on hardware and scene complexity. The extra readers pause after 12 seconds without polling. Avoid opening the same physical camera twice. Never commit stream credentials.

* **Plate OCR** reads up to ten plate crops per frame. Only a recognized Indian state and supported registration format with mean character score of at least 0.80 display as text. BH series, unusual layouts, blur and small plates can produce missing or incorrect readings.
* **Helmet and triple riding** use detected people overlapping a motorcycle. Three associated people trigger a review flag. A missing helmet requires an explicit no-helmet detection around a rider's head. Crowds, occlusion and nearby pedestrians can affect associations.
* **Phone alerts** require a phone near a rider or a driver candidate. For front-facing views select the driver's side of the image in Calibration or set `driver_side` to `left` or `right` for another feed. The default `off` disables car driver attribution. A visible phone alone cannot establish who used it.

Scores are model outputs. Review the image before acting. These samples do not issue fines or perform identity lookups. Additional camera previews stay in memory. The existing primary video upload and evidence storage still apply.

The installer checks SHA-256 hashes for [YOLO26n](https://github.com/ultralytics/assets/releases/tag/v8.4.0), [helmet detection](https://huggingface.co/Smolry/Helmet-classifer), [plate detection](https://huggingface.co/morsetechlab/yolov11-license-plate-detection) and [Fast Plate OCR](https://github.com/ankandrew/fast-plate-ocr). Check upstream licenses before redistribution. Set `$env:TEST_ROAD_MODELS="1"` to include the two-video OCR test when running pytest.

## Operator controls

Start with the general detector and connect with an operator token. Use `--source 0` for a webcam or upload a local video.

**All objects** is on by default. The general models recognize 80 categories including people, animals, everyday objects, bicycles, cars, motorcycles, buses, trucks, trains, boats and airplanes. The junction camera panel shows counts separately from plate readings and safety alerts. Trains, boats and airplanes are display-only. Detection depends on confidence, visibility and the installed weights. The synthetic demo uses a smaller set of simulated objects.

The dashboard lists active categories. With a custom IDD checkpoint, install the general model using `scripts/install_road_models.py` for broader coverage. Extra vehicles from the secondary model are advisory. Fast mode skips extra crops and enhancement, which can reduce detection of small objects.

**Review cases** opens pending events. Check the evidence, enter a reason and either approve or reject. Approval creates a local demo citation. The demo pipeline sends generated identities only to the sandbox. Keep the demo in sandbox mode. Replay covers up to five seconds on each side of a detection. Local operator footage and correction images are unredacted and stored under `data/operations`. Use only authorized footage.

**Correct detections** saves reviewed frames and YOLO annotations for later training. **Analytics & reports** includes camera counts, lighting reviews, PDF downloads and a model comparison. The current comparison uses the available IDD road checkpoint and the earlier pilot on the same 128 frames. The Streamlit dashboard permits write actions only for operators.

## Final-year BCA demonstration

**Project question.** How reliably can a camera identify vehicles and surrounding objects in mixed traffic?

1. Run `python -m src.main --source synthetic_sim`, open the dashboard and connect with an operator token. Select **All objects**.
2. Select a short road video and run detection. Pause on a busy frame. Point out a correct vehicle label and inspect an overlapping or distant vehicle for a missed or incorrect detection. Tracking IDs help follow the same vehicle across frames.
3. Explain the historical IDD training experiment. The examples and benchmarks below describe the earlier model with autorickshaw detection enabled. The project starts from pretrained YOLO weights and fine-tunes on the Indian Driving Dataset. Its published split contains 33,569 training images, 4,196 validation images and 4,197 held-out test images.
4. Show the three frames below in order. Explain how a missed vehicle and a false alarm affect the counts differently.

### How well did the newer model recognize autorickshaws?

On the same 128 held-out road frames, the original fine-tuned pilot found **0 of 106** labeled autorickshaws. The newer ten-class YOLO26n found **8 of 106**, missed **98**, and raised **15 false alarms** at confidence 0.25. Each prediction could match one label at an intersection over union (IoU) of at least 0.50. [Same-frame comparison](reports/idd-road-vehicles/pilot-comparison.json) · [Open the three-frame presentation](reports/idd-road-vehicles/presentation.html)

**1. Success.** A yellow-and-green autorickshaw waits ahead at the junction, and the model's green prediction closely follows the yellow dataset box.

![Rear view of an autorickshaw with matching prediction and dataset boxes](reports/idd-road-vehicles/success.jpg)

**2. Miss.** An autorickshaw fills the left foreground beside a red car, but no autorickshaw prediction matched its yellow box.

![Side view of an autorickshaw with its unmatched dataset box](reports/idd-road-vehicles/miss.jpg)

**3. False alarm.** The camera faces the rear of a green BMTC bus, which the model labeled as an autorickshaw with a score of 0.36.

![Rear of a bus inside a red box showing the incorrect autorickshaw prediction](reports/idd-road-vehicles/false-alarm.jpg)

Frames from the Indian Driving Dataset, IIIT Hyderabad, YOLO conversion by Mridankan Mandal. Colored boxes show the evaluation results. [Dataset terms](datasets/indian_driving_dataset_idd/IDDDetectionsYOLODataset/license.md)

### Choosing the confidence cutoff

The 48 validation frames contained 15 labeled autorickshaws. Each row uses the same checkpoint, full-frame CPU inference at size 640, and the same matching rule.

| Confidence | Found | Missed | False alarms |
| ---: | ---: | ---: | ---: |
| 0.15 | 1 | 14 | 4 |
| 0.25 | 1 | 14 | 3 |
| **0.40** | **1** | **14** | **1** |

We selected **0.40** by the highest validation F1 score, which balances precision and recall. Lowering the cutoff recovered no additional labeled autorickshaws on validation. On the 128 held-out pilot frames, 0.40 found **5 of 106**, missed **101**, and produced **7 false alarms**. Compared with 0.25, the higher cutoff avoided eight false alarms and lost three correct detections. The small validation sample limits how confidently we can apply this choice to other roads. [Counts, checkpoint checksum and frame IDs](reports/idd-road-vehicles/confidence-check.json)

The automated tests check software behavior. Detector accuracy requires predictions compared with human-labeled objects. See the [preliminary helmet and belt checks](reports/general/README.md) for separate results.

### Live demo timing

The dashboard detection list showed **idd-road-vehicles-yolo26n.pt** as the only vehicle detector. This checkpoint includes its own autorickshaw class. At the selected 40% cutoff, the live pipeline processed all **600 frames** of `42479-431756043_medium.mp4` (1280 × 720, 29.97 fps). The clip lasts **20.02 seconds** and took **96.44 seconds** to process on this laptop's Intel Core i5-12450HX CPU, averaging **6.22 frames per second**. That is about **4.8 times the clip duration**. Timing covers one complete playback loop after warm-up, including live preprocessing, detection, tracking and overlays. Startup and browser video delivery are outside the measurement. [Recorded timing](reports/idd-road-vehicles/demo-timing.json)

### Vehicle detection pilot

We compared the pretrained YOLO26n checkpoint with the same model fine-tuned for five epochs on 256 Indian Driving Dataset frames. We reserved another 48 frames from the training split for validation and used the best validation checkpoint. Both models saw the same 128 randomly sampled frames from the dataset's internal test split. The three sets have no byte-identical images. Frames may come from related drives, so these results describe this sample.

| Vehicle | Labeled objects | Pretrained precision | Pretrained recall | Fine-tuned precision | Fine-tuned recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Car | 325 | 75.6% | 46.8% | 57.2% | 49.8% |
| Motorcycle | 309 | 78.4% | 22.3% | 57.3% | 27.8% |
| Autorickshaw | 106 | — | 0.0% | — | 0.0% |

Fine-tuning found 10 additional labeled cars and 17 additional motorcycles, while increasing false positives for both. The pretrained model has no autorickshaw class. The pilot learned with that class available but issued zero autorickshaw predictions at 0.25 confidence. Precision is undefined when a model makes zero predictions.

![Yellow box marks a labeled autorickshaw partially hidden behind a silver car in the center of the lane.](reports/idd-pilot/missed-autorickshaw.jpg)

The yellow box marks the dataset annotation for an autorickshaw partially hidden behind the silver car. The fine-tuned checkpoint missed it. Frame from the Indian Driving Dataset, IIIT Hyderabad, YOLO conversion by Mridankan Mandal. The annotation overlay was added for this comparison. [Dataset terms](datasets/indian_driving_dataset_idd/IDDDetectionsYOLODataset/license.md)

Both models used full-frame inference at image size 640, with the same confidence cutoff (0.25) and one-to-one, same-class matching at IoU ≥ 0.50. The comparison measures the two checkpoints independently of the live dashboard's tracking and auxiliary detectors. The pilot used seed 42, training size 320, and batch size 8. The training and validation samples came from the locally available portion of the source training split. [Raw counts and test frames](reports/idd-pilot/comparison.json) · [Exact split membership](reports/idd-pilot/splits.json)

To rerun the comparison with the local pilot files:

```powershell
.\.venv\Scripts\python.exe -m scripts.compare_idd_vehicles --data datasets/idd_vehicle_pilot/data.yaml --baseline assets/models/yolo26n.pt --trained runs/indian_vehicle_training/idd_pilot/weights/best.pt --output reports/idd-pilot
```

The [autorickshaw follow-up experiment](reports/idd-coverage/README.md) includes training-label counts, ten annotated training frames, the expanded training set comparison and a worked example from the configured live detector.

### Ask about a pilot result

Open **Pilot results** on the main dashboard, connect with an operator token, and
ask about the annotated frame or the evaluation. For example, try “Did motorcycle
recall improve?” or “Was the miss caused by the silver car blocking it?”
Each response includes links to the project evidence used.

The assistant fits a local TF-IDF question classifier from labeled examples in
`src/services/pilot_questions.json` on first use. It recognizes common vehicle
names such as bikes and autos and reads values from the current pilot report.
It can compare precision and recall, calculate missed detections and false alarms,
and explain a change in percentage points. These answers work offline.
Run `.\.venv\Scripts\python.exe -m pytest tests/test_pilot_accuracy.py -q` to
check the offline answers and their sources against 16 separately written questions.

For generated answers, install Ollama on the machine running the API, start its
local service, and run `ollama pull llama3.2:1b`. To use a different installed
model, set `PILOT_OLLAMA_MODEL` in the project's `.env` and restart the API.
The assistant sends the question and retrieved pilot text to the local service
at `127.0.0.1:11434`. If the service is unavailable, the dashboard displays
the retrieved evidence directly. For open-ended questions, generated statements
must match sentences in the cited evidence. Questions about the cause of the example miss
use the verified frame explanation.

## Advanced feature suite

The project includes local prototype implementations for:

- rule-based citizen voice-style assistant
- explainable violation notices with fine, section and evidence-quality output
- duplicate challan prevention within a configurable time window
- offline challan queue and local synchronization status
- citizen appeal submission, evidence upload and operator review
- corridor risk scoring from existing violation records
- citizen safety reports and local SOS records
- privacy-aware evidence snapshots with detected face blurring
- evidence-access audit logging
- model-quality accuracy, confidence and lighting-condition event tracking
- existing CSV and operator exports for challan records
- Indian registration-mark format and driver-name text validation (not identity verification)

The REST endpoints are grouped under `/api/assistant`, `/api/violation`,
`/api/violations`, `/api/challans`, `/api/appeals`, `/api/risk_summary`,
`/api/model_quality`, and `/api/privacy`. They use the existing bearer-token
authentication and are available with a local-only demo configuration.
These features remain prototypes: they do not send real challans, contact
government systems or emergency services, or provide legally validated
accident predictions.

`POST /api/vehicle/validate` accepts JSON fields `plate` and `driver_name`.
It checks plate syntax against the Indian state-code list, reports local RTO
directory coverage, and validates the name's text format. It does not perform
plate OCR, confirm an RTO registration, or verify a driver's identity.

## Open this project in VS Code

Open `C:\project\CAPSTONE PROJECT` as the workspace folder. The workspace should
show the application source, Streamlit dashboard, data, model, uploads, and
evidence folders in Explorer.

## Run project checks

The GitHub Actions workflow runs the test suite, Python syntax compilation,
and a dependency vulnerability audit on pushes and pull requests. Run the
same core checks locally with:

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx httpx2
.\.venv\Scripts\python.exe -m compileall -q src dashboard scripts tests
.\.venv\Scripts\python.exe -m pytest -q
```

## Set up from Windows Terminal

```powershell
cd "C:\project\CAPSTONE PROJECT"
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

The `.env` file is optional for the default local SQLite configuration. Do not
put database passwords or other secrets in source files.

## Configure local PostgreSQL

The project can provision a dedicated `traffic_app` role and `traffic_safety`
database on the local PostgreSQL service. Run the setup utility from a terminal;
it prompts for the PostgreSQL administrator password without echoing it, creates
a generated app password, verifies the connection, and writes the URL only to
the ignored local `.env` file:

```powershell
.\.venv\Scripts\python.exe scripts\configure_postgres.py
```

The setup utility refuses to overwrite an existing role or database. For
different names or a non-default local server, use `--host`, `--port`,
`--admin-user`, `--database`, and `--app-user`.

To copy existing records from the local SQLite stores and violation CSV into
PostgreSQL, run:

```powershell
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py
```

The migration is repeatable: rows with existing primary/unique keys are left
unchanged, and the SQLite files and CSV are retained as a backup. Once
`DATABASE_URL` is configured, both the FastAPI app and the Streamlit records
viewer use PostgreSQL; new violation records are written to PostgreSQL as well
as the local CSV. Video files, YOLO model weights, and evidence images remain
on disk rather than being stored as large database blobs.

## Configure API access control

The REST API protects registry searches, violation/evidence exports, reports,
telemetry, and other non-health endpoints with bearer tokens. Viewer tokens can
read protected data; operator tokens can also change settings, switch sources,
upload video, trigger local simulations, and create reports. Access is denied
when credentials are missing or invalid. Generate separate random tokens in
the ignored local `.env` file:

```powershell
.\.venv\Scripts\python.exe scripts\configure_api_access.py
```

Restart the API process after generating or rotating tokens so it reloads the
local `.env`. On the browser dashboard, paste the operator token into the
**API token** field and click **Connect**. Wait for “Connected as operator”
before uploading video, starting WebRTC, switching video sources, or changing
traffic settings. A viewer token only allows protected read requests. The
dashboard checks the token before enabling authenticated requests and displays
the API's error instead of sending unauthenticated actions. The browser keeps
the token in page memory only; refreshing or closing the page requires
reconnecting.

Copy the appropriate token from `.env` into the browser dashboard, API
Explorer, or read-only Streamlit viewer. Keep `.env` private; never paste
tokens into source control, screenshots, issue trackers, or chat. Re-run the setup script
to rotate both tokens. Shared tokens grant role-level access. For individual accounts, short-lived sessions and administrative audit access, follow the [account guide](docs/release.md). Keep the app on loopback. Network deployment needs HTTPS, deployment-specific access controls and review.

For a local demonstration only, token prompts can be disabled with
`--local-demo-no-auth`. The option is rejected unless `--host` is `localhost`
or a loopback IP, and it disables authentication for local API actions. Never
use it on a network-accessible host; normal token authentication remains
enabled by default.

Video uploads require an operator token, an MP4/AVI/MOV/MKV extension and video
content type, a decodable frame, and are limited to 500 MiB. Appeal evidence
requires an image format matching its JPG/PNG extension, valid decoded image
content, and is limited to 20 MiB. Evidence and
violation endpoints send `Cache-Control: no-store`; this does not encrypt data
at rest. For any network deployment, put the service behind HTTPS, keep the
application ports private, use encrypted storage and backups, define a lawful
retention/deletion policy for plate and video data, and restrict file/database
permissions. The included app is a local prototype; these controls alone do
not make it production-ready or compliant with any jurisdiction's privacy law.

## Train YOLO26n for Indian road vehicles

The [Indian Driving Dataset-Detections (YOLOv11 format) on Kaggle](https://www.kaggle.com/datasets/redzapdos123/indian-driving-dataset-detections-yolov11)
contains about 42,000 labeled images across 15 classes, including cars,
motorcycles, autorickshaws, buses, trucks, bicycles, and riders. The dataset
download is about 22 GB. It is intended for academic/non-commercial research;
review the dataset's current terms before use or redistribution.

Set up Kaggle's local OAuth login (or another supported local API credential)
without sharing tokens in chat or committing them:

```powershell
.\.venv\Scripts\python.exe -m pip install kaggle
.\.venv\Scripts\python.exe -m kaggle auth login
```

Then download and extract the dataset:

```powershell
.\.venv\Scripts\python.exe -m kaggle datasets download `
  redzapdos123/indian-driving-dataset-detections-yolov11 `
  -p datasets\indian_driving_dataset_idd `
  --unzip
```

Train from the COCO-pretrained YOLO26n checkpoint. The `batch=-1` option lets
Ultralytics select a batch size for available GPU memory; use a CUDA-enabled
PyTorch installation for `device=0`. This workspace currently has CPU-only
PyTorch even though an NVIDIA GPU is present. Install a compatible Windows
CUDA build using the [official PyTorch selector](https://pytorch.org/get-started/locally/),
then verify `torch.cuda.is_available()` returns `True`. On a CPU-only
installation, change it to `device=cpu`, but expect training on this full
dataset to take substantially longer.

```powershell
.\.venv\Scripts\python.exe -m scripts.train_yolo_vehicles `
  --epochs 100 --imgsz 640 --batch -1 --device 0 `
  --workers 4 --patience 20 --seed 42
```

The best checkpoint is saved to
`runs\indian_vehicle_training\yolo26n\weights\best.pt`. After training, evaluate
on the dataset's held-out test split (not the validation split used during
training). The dataset README says its labeled test split was created from
original training data rather than the official test data, so treat this as an
internal holdout and also evaluate on separately collected, representative
footage before making accuracy claims:

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_yolo `
  --images datasets\indian_driving_dataset_idd\IDDDetectionsYOLODataset\test\images `
  --labels datasets\indian_driving_dataset_idd\IDDDetectionsYOLODataset\test\labels `
  --model runs\indian_vehicle_training\yolo26n\weights\best.pt `
  --output reports\indian_vehicle_test.json
```

This vehicle checkpoint is kept separate from the app's default COCO model.
Review the per-class metrics and representative false positives/negatives
before selecting it for application inference. The dataset's 15 classes differ
from COCO, so downstream features must be checked against those class names.

The e-challan gateway defaults to local sandbox simulation. Selecting
`--env PRODUCTION` alone does not enable external transmission: dispatch is
disabled unless an authorized provider has supplied `RTO_API_BASE` (HTTPS),
`RTO_API_TOKEN`, and a unique `RTO_HMAC_SECRET` of at least 32 characters in
the private `.env` file. No government API credentials or service connection
are included with this project. Verify the provider's integration contract and
approval before enabling any real dispatch.
Citizen SOS requests create local records only; they do not contact police,
ambulance, or emergency services. Signal-control and green-corridor actions
also affect only this prototype's in-memory simulation.

## Configure the YOLO26 detector

With no model override, the traffic pipeline looks in `assets/models` for
`yolo26s.onnx`, `yolo26s.pt`, `yolo26n.pt` or the installer?s `road-scene.pt`,
in that order. Only the IDD fallback is included in Git. The ONNX model uses
the matching `yolo26s.labels.json` file. To use the Ultralytics
checkpoint instead, install project dependencies and download it to
`assets/models/yolo26s.pt`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from ultralytics import YOLO; from pathlib import Path; p=Path('assets/models/yolo26s.pt'); p.parent.mkdir(parents=True, exist_ok=True); YOLO('yolo26s.pt').save(str(p))"
```

Set `YOLO_MODEL_PATH` in `.env` or pass `--model` to choose another `.pt`
checkpoint or compatible `.onnx` export. If PyTorch cannot load a configured
`.pt` checkpoint and a sibling `.onnx` model with its labels file exists, the
detector logs a warning and uses that ONNX model instead.

The detector uses the selected camera mode, class-aware NMS to merge crop results, and the
project's IoU tracker. Autorickshaw labels are excluded before tracking,
including when using older IDD checkpoints. No specialist model is loaded.
People appear as persons. The supplied weights have no male/female classes.

In Camera calibration, position the two horizontal lines across one road
corridor. Enter their measured ground distance and confirm the checkbox.
Video files use media timestamps and cameras use acquisition-time estimates.
Speeds are averages between lines, based on the bottom of each tracked box.
Select the permitted direction for a one-way view. For a divided road, select
the left and right flow directions and align the vertical divider with the roadway.
A track crossing the two lines on different sides has unknown direction compliance.
Use the unrestricted setting for curved roads or views without a consistent divider. Calibrate again after switching sources.

For seat-belt review, choose the driver's image side only for a front-facing
view with a consistent orientation. The classifier needs a single sufficiently
large person detection inside that side of the vehicle and three consistent
observations. Unknown is expected for distant, occluded or mixed-view traffic.
The classifier reports a tentative observation in the overlay and detections API.
It does not issue seat-belt notices. To install the same local ONNX asset on
another machine, download [the RISEF model (AGPL-3.0)](https://huggingface.co/RISEF/yolov11s-seatbelt/resolve/main/weights/best.onnx)
to `assets/models/driver-seatbelt.onnx` (SHA-256
`bb945fdd1750dc4fdd98b4683a605ac6a1c9c7f4417324faf76b0c1b4f319df2`).
The [model card](https://huggingface.co/RISEF/yolov11s-seatbelt) describes
the windshield training data and class imbalance.

A local comparison sampled 15 validation crops for each of five classes from
the cached guisahanes traffic-violation dataset (75 images). With confidence
0.30 and same-class IoU of at least 0.50, the nano model matched 21 labels
and the small model matched 32. The small model produced 114 predictions
of those five classes, including 82 unmatched boxes. Each source crop had
one target annotation; background objects were not exhaustively verified.
Small-model matches out of 15 were person 9, car 6, truck 7, bus 7 and
motorcycle 3. Sampling used Python seed 42 on sorted label paths, drawing
classes in that order. These are crop-level checks. Camera-level speed,
direction and driver-belt accuracy still require reference measurements.

## Indian vehicle registration codes

The local vehicle-code library recognizes the current registration prefixes
for all 28 states and 8 union territories, legacy prefixes, and RTO/district
registration codes. Lookups are available through
`src.services.india_vehicle_codes.lookup_indian_vehicle_code`; registry
profiles also include the parsed state and RTO code.

The RTO directory in `data/india_rto_codes.csv` is based on the community
[India-Codes RTO dataset](https://github.com/kishorek/India-Codes) and is
supplemented for Telangana and Ladakh using the
[RTO district reference list](https://en.wikipedia.org/wiki/List_of_RTO_districts_in_India).
The Telangana and Ladakh rows are adapted from the Wikipedia reference under
the [CC BY-SA 4.0 license](https://creativecommons.org/licenses/by-sa/4.0/);
the attribution and source link are retained here.
The directory may be incomplete or out of date, some RTO codes cover multiple
areas, and it is not an official government or VAHAN lookup. Treat a match as
registration-prefix identification only; verify current jurisdiction with the
relevant transport department before using it for enforcement or legal
decisions. Vehicle owner and status details in the local registry remain
simulated unless connected to an authorized data source.

## Collect real-world traffic data

The included `assets/models/yolo26s.pt` is a general COCO-pretrained detector;
it is not trained on this project's road-camera footage. The local databases,
violation CSV, and evidence images are application records, not a labeled
object-detection dataset. To build project-specific evaluation data, collect
traffic videos and create human-reviewed bounding-box labels.

1. **Choose a permitted source.** Prefer videos recorded with a camera or
   dashcam you are authorized to use, especially footage from a camera angle
   similar to the one this project will process. Public sources such as
   [India Driving Dataset (IDD)](https://idd.insaan.iiit.ac.in/),
   [BDD100K](https://bdd-data.berkeley.edu/), and
   [UA-DETRAC](https://detrac-db.rit.albany.edu/) may also be useful. Before
   downloading or using any source, check its current access rules, license,
   attribution requirements, and permitted use. These datasets may provide
   images and labels rather than videos, and their labels are not guaranteed
   to match this project's format or classes.
2. **Protect privacy and preserve provenance.** Only collect or retain footage
   when you have permission and a lawful basis. Road video may contain faces
   and number plates; restrict access, avoid publishing raw footage, and follow
   applicable privacy rules. Keep a note of each source, capture date, camera
   conditions, and any usage restrictions. Do not treat simulated registry
   entries or violation records as verified ground truth.
3. **Copy video files into the project.** Put authorized local videos in
   `uploads\videos`, then check their names:

   ```powershell
   Get-ChildItem .\uploads\videos -File
   ```

   The project's preparation tool accepts video file paths; it does not
   download public datasets or convert arbitrary dataset annotation formats.
   The video must be readable by OpenCV. Use distinct video filenames within
   each split because sampled image names are derived from the video filename.
4. **Separate source videos into splits before sampling.** Use different
   recordings for training, validation, and test. Do not put frames from the
   same recording in multiple splits; nearby frames are too similar and can
   make the test score misleading. For a first trial, sample a manageable
   number of frames from several different recordings, then inspect the images
   and increase coverage for underrepresented conditions such as night, rain,
   distant vehicles, and crowded roads.
5. **Sample frames using the project tool.** Replace the example paths with
   your actual filenames. Repeat each option to add more videos to that split:

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.prepare_yolo_dataset `
     --train-video "uploads\videos\train_day.mp4" `
     --train-video "uploads\videos\train_night.mp4" `
     --val-video "uploads\videos\validation.mp4" `
     --test-video "uploads\videos\heldout_test.mp4" `
     --frames-per-video 100
   ```

   The tool samples approximately evenly spaced frames into
   `datasets\traffic\images\{train,val,test}`. It requires at least one
   `--test-video`. Choose different held-out test videos that represent the
   intended deployment conditions; do not use test footage to tune the model.
6. **Review and annotate all images.** Run the bundled annotator once for
   each split. Draw a box for every visible object from the supported classes:
   person, bicycle, car, motorcycle, bus, and truck. Save empty label files
   for reviewed images that contain none of those objects. The classes are
   COCO IDs `0, 1, 2, 3, 5, 7`, which match the corresponding class IDs in the
   included COCO checkpoint:

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.annotate_yolo `
     --images datasets\traffic\images\train `
     --labels datasets\traffic\labels\train
   .\.venv\Scripts\python.exe -m scripts.annotate_yolo `
     --images datasets\traffic\images\val `
     --labels datasets\traffic\labels\val
   .\.venv\Scripts\python.exe -m scripts.annotate_yolo `
     --images datasets\traffic\images\test `
     --labels datasets\traffic\labels\test
   ```

   Check annotations for missed objects, incorrect classes, and loose or
   inconsistent boxes. Do not use model predictions as ground truth. If using
   a public dataset's existing annotations, first verify its class meanings,
   box format, and class IDs and convert them only when they genuinely
   correspond to these project classes.

**Important training limitation:** This workflow prepares and labels data for
evaluation of the included COCO detector. The repository does not currently
provide an end-to-end training command. Do not create a six-class training
configuration and feed it the annotator's labels unchanged: those labels use
COCO IDs `0, 1, 2, 3, 5, 7`, not consecutive IDs `0` through `5`. Custom
training requires a consistent class-ID mapping across labels, dataset
configuration, evaluation, and application inference.

## Evaluate and compare YOLO models

Once every test image has a manually reviewed label file, run evaluation only
on the held-out test split. The labels use standard YOLO detection format:
`class_id x_center y_center width height`, normalized to `[0, 1]`. Class IDs
are the corresponding COCO IDs used by the included COCO-pretrained detector.
Do not use model-generated predictions as ground truth. Evaluation requires a
label file for every image and at least one labeled object in the evaluation
set; the evaluator fails on missing labels rather than silently treating them
as negative images.

```text
datasets\traffic\images\val\highway\frame001.jpg
datasets\traffic\labels\val\highway\frame001.txt
```

After all evaluation images are reviewed and labeled, evaluate only the held-out
test split:

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_yolo `
  --images datasets\traffic\images\test `
  --labels datasets\traffic\labels\test `
  --model assets\models\yolo26n.pt `
  --output reports\yolo-evaluation.json
```

The JSON report includes precision, recall, F1 at confidence `0.25`, mAP@0.5,
mAP@0.5:0.95, per-class AP, false positives/negatives, model-load time, and
mean/median/p95 inference latency. The evaluator uses a `0.001` minimum
inference confidence by default for the mAP confidence curve; tune it with
`--min-confidence` if needed, and use `--metric-confidence` to change the
precision/recall operating point. Compare models on the exact same test images
and labels. Record the test image/object counts, video sources, model checkpoint,
settings, hardware, and known limitations when presenting the metrics. The
repository does not include a pre-labeled traffic benchmark, so do not claim
evaluation results until the sampled frames have been independently reviewed
and labeled.

## Run the applications

Run the main FastAPI traffic safety system:

```powershell
.\.venv\Scripts\python.exe -m src.main
```

It prints the web dashboard, API explorer, and REST API URLs in the terminal.
Use `Ctrl+C` in that terminal to stop it.

To run without token prompts on this computer only:

```powershell
.\.venv\Scripts\python.exe -m src.main --local-demo-no-auth
```

The separate read-only Streamlit viewer for the local database and violation
records can be started with:

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

In VS Code, use **Terminal → Run Task** and choose either app task.

## Project layout

```text
CAPSTONE PROJECT/
├── .vscode/                 VS Code interpreter and terminal tasks
├── assets/models/           Local YOLO26 checkpoint
├── scripts/                 Dataset preparation, annotation, evaluation, and DB utilities
├── dashboard/               Read-only Streamlit records viewer
├── data/                    SQLite sources and violation CSV (migration inputs)
│   └── india_rto_codes.csv  State/UT and RTO registration-code reference
├── evidence/violations/     Captured violation snapshots
├── src/
│   ├── main.py              FastAPI entry point, lifecycle, and routes
│   ├── config.py            Environment, paths, and database configuration
│   ├── services/
│   │   ├── integrations.py  Traffic engines and data integrations
│   │   ├── india_vehicle_codes.py  State/UT and RTO registration-code lookup
│   │   ├── pipeline.py      Video capture, inference, and safety analysis
│   │   ├── traffic.py       Compatibility exports for traffic services
│   ├── web/
│   │   └── pages.py         Dashboard and API-explorer HTML
│   ├── yolo_detector.py     YOLO inference and tracking
│   └── detection_overlay.py Detection visualization
├── uploads/
│   ├── citizen_uploads/     Citizen report attachments
│   └── videos/              Uploaded traffic videos
├── tests/                   Automated tests
├── ARCHITECTURE.md          System components, runtime/data flow, and limits
├── .env.example             Local configuration template
├── requirements.txt         Python dependencies
└── README.md
```

The primary FastAPI application uses paths relative to this project root, so
database files, model weights, uploads, and evidence stay in their respective
folders even when it is launched with `python -m src.main`.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component diagram, video
inference flow, persistence model, service interfaces, and known limitations.
