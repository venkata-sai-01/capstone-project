# Indian road vehicle detector

This YOLO26n model uses ten vehicle labels from the Indian Driving Dataset. The source has explicit labels for autorickshaws, bicycles, buses, cars, caravans, motorcycles, trailers, trains and trucks, plus a catch-all vehicle label. It provides no separate labels for tractors, ambulances, scooter subtypes or vehicle makes. Its training objective is to recognize vehicles in individual images, including parked vehicles. Motion requires observations across video frames.

## Training data

The training set contains 640 images from the locally available portion of the source training split. All vehicle annotations were retained and remapped to ten consecutive class IDs. Images without vehicles can serve as background examples. The 48 validation frames came from the earlier project pilot. The test set contains 192 images from the source test split. The sampling procedure prioritized rare classes, then filled the remaining slots using a seeded shuffle. It excluded byte-identical images across the three sets. Nearby frames from the same drive can still look similar. The test distribution therefore should not be used to estimate how often vehicles occur on Indian roads. [Frame lists](splits.json) · [Labeled object counts](coverage.json)

Training started from the pretrained YOLO26n checkpoint, using eight epochs, image size 416, batch size 8, CPU and seed 42. The checkpoint was selected using validation performance. Validation contained no labeled caravans or trailers and only one train.

## Run in the dashboard

From the project root in PowerShell, select the trained model for the current session.

```powershell
.\.venv\Scripts\python.exe -m src.main --model assets/models/idd-road-vehicles-yolo26n.pt --source uploads/videos/42479-431756043_medium.mp4
```

## Held-out results

The full-frame evaluation used image size 640, confidence 0.25 and one-to-one same-class matching at IoU of at least 0.50. [Raw counts and checkpoint checksum](evaluation.json)

| Vehicle | Correct / labeled | False alarms | Recall |
| --- | ---: | ---: | ---: |
| autorickshaw | 15 / 147 | 22 | 10.2% |
| bicycle | 0 / 12 | 0 | 0.0% |
| bus | 24 / 61 | 38 | 39.3% |
| car | 151 / 424 | 74 | 35.6% |
| caravan | 0 / 8 | 0 | 0.0% |
| motorcycle | 162 / 511 | 87 | 31.7% |
| trailer | 0 / 3 | 0 | 0.0% |
| train | 0 / 6 | 0 | 0.0% |
| truck | 28 / 145 | 33 | 19.3% |
| vehicle fallback | 0 / 111 | 0 | 0.0% |

On the original 128 pilot frames the new checkpoint found 8 of 106 autorickshaws with 15 false alarms. The original pilot found zero. Correct motorcycle detections rose from 86 to 96, and correct car detections fell from 162 to 140. The model, data selection and training settings differ across runs, so the comparison cannot isolate any one cause. [Same-frame comparison](pilot-comparison.json)

The [three-frame presentation](presentation.html) illustrates the 0.25 cutoff with a success, a miss, and a false alarm. Open the local HTML file in a browser and use the arrow keys to advance. For the live demo, set the dashboard's confidence slider to 40%. The [validation and held-out results](../../README.md#choosing-the-confidence-cutoff) explain the trade-off.
