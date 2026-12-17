# General camera evaluation

The active YOLO26s PyTorch detector was evaluated on the CPU using the same frames for each paired comparison. Autorickshaw detection remains excluded. These experiments did not train or replace any weights.

## Vehicle detection

| Sample | Mode | Correct / labeled | False positives | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 128 IDD frames | Previous | 374 / 803 | 121 | 75.6% | 46.6% | 57.6% |
| 128 IDD frames | Detailed | 395 / 803 | 160 | 71.2% | 49.2% | 58.2% |
| 128 IDD frames | Fast | 340 / 803 | 127 | 72.8% | 42.3% | 53.5% |
| 24 rainy frames | Previous | 111 / 256 | 20 | 84.7% | 43.4% | 57.4% |
| 24 rainy frames | Detailed | 127 / 256 | 36 | 77.9% | 49.6% | 60.6% |
| 24 clear night frames | Previous | 77 / 280 | 22 | 77.8% | 27.5% | 40.6% |
| 24 clear night frames | Detailed | 103 / 280 | 50 | 67.3% | 36.8% | 47.6% |

Detailed mode recovered more vehicles and produced more false alarms. Fast mode prioritizes throughput. The precision drop is important for any operator using the system. Even in Detailed mode, most night vehicles were missed.

The previous general configuration used 40% confidence, gamma correction, CLAHE and overlapping crops. Both current modes use a 25% display cutoff. This comparison measures the combined change. Detections below 40% are excluded from new speed and incident observations. The aggregate includes cars, motorcycles, buses, trucks, bicycles and trains. Predictions match same-class labels once in descending confidence order at IoU of at least 0.5. These are frame detections, not counts of distinct vehicles. IDD was used in development and is a regression check. The 48 weather frames are separate from the initial exploration. Their small size limits generalization.

[Previous IDD counts](yolo26s-test-baseline-fitted.json) · [Detailed counts](yolo26s-test-detail-fitted.json) · [Fast counts](yolo26s-test-raw-fitted.json) · [Weather sample IDs and counts](weather-holdout.json)

Real weather samples come from [BDD100K-enriched](https://huggingface.co/datasets/lance-format/BDD100K-enriched). The script takes the first 24 non-duplicate rows for each group beginning at offset 1000 of the viewer train split. Rainy includes all times of day. Clear night excludes rain. The images and labels are cached locally under tmp. Upstream order may change. Compare sample IDs when reproducing.

## Runtime

[CPU timing](stream-modes.json) uses 100 frames per mode after ten warmup frames from the local 1280 × 720 clip 42479-431756043_medium.mp4. This includes capture, preprocessing, inference, tracking, overlays and the local operations pipeline. Browser delivery and startup are excluded. The older 6.22 FPS report used a different model and configuration.

## Helmet and seatbelt checks

[Results](safety.json) count unknown predictions as misses. These checks use supplied regions. They do not validate automatic rider association, driver localization or the three-frame confirmation rule.

* I visually labeled [20 selected IDD rider boxes](helmet-review.json) before running the helmet model. The model got 17 correct and abstained on three. Three of four missing helmets were found. These are preliminary AI-reviewed examples with clear heads, not an independent human audit.
* The [external seatbelt test split](https://github.com/eylulozun/SeatbeltDetection/tree/f8ea35bf7856982eec66398910455b5a19e9f08e/test) contains 81 images and 98 labeled regions. Class 0 means absent and 1 means worn. The classifier got 54 correct, returned eight unknowns, and detected only two of 34 missing belts with eight false alerts. The images include noisy passenger and interior views, which differ from the [model's intended windshield crops](https://huggingface.co/RISEF/yolov11s-seatbelt). Overlap with upstream model training data is unverified. Do not use these estimates to decide violations.

## Reproduce from the project root

Use the project virtual environment and local model files. Place the IDD pilot images and labels under datasets/idd_vehicle_pilot. Place the linked seatbelt test folders images and labels under tmp/belts/test. Only the weather command downloads samples.

```powershell
python -m scripts.benchmark_general --split test --mode baseline --threshold 0.4
python -m scripts.benchmark_general --split test --mode detail --threshold 0.25
python -m scripts.benchmark_general --split test --mode raw --threshold 0.25
python -m scripts.benchmark_stream --frames 100
python -m scripts.check_real_weather
python -m scripts.check_safety_models --belts tmp/belts/test
```
