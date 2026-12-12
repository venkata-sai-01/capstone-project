# Autorickshaw training coverage

| Vehicle | Original training images containing vehicle (of 256) | Original labeled training objects | Original fine-tuned test recall |
| --- | ---: | ---: | ---: |
| Car | 97 | 301 | 49.8% |
| Motorcycle | 137 | 298 | 27.8% |
| Autorickshaw | 48 | 80 | 0.0% |

## Review of ten training frames

Yellow boxes show the original IDD autorickshaw annotations. Frames 3 and 7 show clear rear views with boxes around recognizable vehicles. Frame 2 includes partially hidden vehicles behind cars. Frames 1, 4, 5, 6 and 9 contain small boxes whose class is difficult to confirm visually. Frames 4–6 share a drive and camera angle. This sample provides little evidence about clear side views. The ten frames were sampled from the 48 autorickshaw-positive training images with seed 42. Frame numbers follow the order in the manifest. [Annotated images](training-review.jpg) · [Frame manifest](review-frames.json)

## Training experiment

We added 64 new images from the available IDD training frames with all their original labels. In 32 images the largest labeled autorickshaw covered less than 1% of the frame. In the other 32 it covered at least 1%. This balances apparent size among the additions. Viewpoint and occlusion were not used for selection. Each added image had a distinct filename and SHA-256 digest from the pilot splits and the other additions. Related frames from one drive may still be present. [Added frame manifest](added-training-frames.json)

The expanded set has 320 images, including 112 with autorickshaws (215 objects), 149 with cars (588 objects), and 190 with motorcycles (585 objects). Both runs started from the pretrained YOLO26n weights, used five epochs, training size 320, batch size 8, CPU and seed 42, and selected the best checkpoint on the same 48 validation frames. The larger set gives the model more optimizer steps per epoch. The experiment measures the combined effect of adding these labeled images at a fixed epoch count.

## Results on the same 128 test frames

Both validation-selected checkpoints used full-frame inference at size 640, confidence 0.25 and same-class IoU of at least 0.50. Re-evaluating the original pilot reproduced its saved per-class counts exactly.

| Vehicle | Test labels | Correct detections, pilot → expanded | False alarms, pilot → expanded | Precision, pilot → expanded | Recall, pilot → expanded |
| --- | ---: | ---: | ---: | ---: | ---: |
| Car | 325 | 162 → 167 | 121 → 171 | 57.2% → 49.4% | 49.8% → 51.4% |
| Motorcycle | 309 | 86 → 96 | 64 → 97 | 57.3% → 49.7% | 27.8% → 31.1% |
| Autorickshaw | 106 | 0 → 0 | 0 → 0 | undefined → undefined | 0.0% → 0.0% |

Both checkpoints made zero autorickshaw predictions at the evaluation threshold. Increasing training coverage alone in this five-epoch run did not recover any of the 106 labeled autorickshaws. Car and motorcycle recall rose while precision fell. These measurements describe one seed on the pilot test frames. [Raw comparison](comparison.json)

## Live demo

Open the dashboard's detection list to show the loaded model filenames. This workspace loaded yolo26s.pt and the auxiliary autorickshaw.onnx detector for the example below. The pilot checkpoints use YOLO26n. The image was processed through the configured detector on a single test frame at the app's default confidence of 0.30. The green car prediction had 92.5% confidence and 0.98 overlap (IoU) with its label. The yellow box marks a labeled autorickshaw for which no autorickshaw prediction reached 0.50 IoU. [Demo frame](demo-frame.jpg)

Image source: Indian Driving Dataset, IIIT Hyderabad, YOLO conversion by Mridankan Mandal. [Dataset terms](../../datasets/indian_driving_dataset_idd/IDDDetectionsYOLODataset/license.md)
