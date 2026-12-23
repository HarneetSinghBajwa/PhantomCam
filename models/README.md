# MediaPipe models

These are unmodified MediaPipe assets by Google and the MediaPipe authors. They run locally. See [Apache 2.0](LICENSE-APACHE-2.0.txt) for the license and [the preflight manifest](../app/preflight.py) for the exact SHA-256 identifiers. The cards linked below identify the matching artifacts and terms.

| File | Bytes | Model card |
| --- | ---: | --- |
| hand_landmarker.task | 7819105 | [Hand Landmarker Full](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) |
| face_landmarker.task | 3758596 | [Face Landmarker](https://huggingface.co/litert-community/MediaPipe-FaceLandmarker) |
| selfie_segmenter_landscape.tflite | 250177 | [Selfie Segmenter Landscape](https://huggingface.co/litert-community/MediaPipe-ImageSegmenter-Selfie-Landscape) |

The hand model estimates hand pose. The face model supplies eye position and the Snap exclusion area. The segmenter estimates the foreground mask. PhantomCam does not create an identity database.
