# Camera and application architecture

```text
Physical camera → latest fresh BGR frame → compositor → explicit output gate → OBS NV12
                         ↓                      ↓
                  local vision tasks      mirrored preview
                         ↓                      ↓
                 gesture state machine     private guides
```

## Isolation

The Qt panel posts commands to the engine. The capture worker and hand worker favor the latest observation. The scene executor prepares masks and graphics separately. The compositor owns the renderer, output connection and visibility. A session epoch invalidates late results after cancellation, reset, configuration changes or a transition. The preview is mirrored and annotated only after output composition. Tutorial diagrams belong to a separate Qt dialog.

Starting preview, accepting a room and arming an effect do not create an OBS producer. The output command requires a fresh camera, registered device and settled session. Stop output cancels retries. While hidden the sender selects the stored room even if a caller supplies another frame. Unplugging a camera suppresses live frames during recovery. The original session compares the DirectShow index, device name and in-memory device path before reopening. Ambiguous replacement requires explicit selection.

## Effects, performance and recovery

The default Deliberate Snap profile uses a half-second contact followed by a separate flick. The original signs, direction checks, hand-release filtering, effect-specific durations and return behavior are preserved. A recognized Snap return reverses the active scene. A pause, backgrounding the panel and the end of a session do not force a hidden user live. On a rendering failure during transition, the engine keeps the hidden state.

Input format stays fixed while the camera runs. Auto measures distinct fresh frames, preferring stable 720p where practical. For slower cameras, Balanced considers faster formats and Performance favors candidates near the fastest measured rate. Quality prioritizes viable 720p. The renderer uses a rolling sample of frame costs, lowers detail under sustained load and restores detail after recovery. OpenGL initialization failure selects the CPU renderer. Hover over the performance row to see input size, format, frame age and latency. The menu exports aggregate counts and timings on request.

The independent [Windows writer](../app/output.py) converts 1280 × 720 BGR to NV12 using three aligned frame slots. It opens a named Windows mapping only after confirmation, rejects an existing mapping and publishes the completion index after both planes. Reconnection backs off at 1, 2, 4 and 8 seconds. Registration, a connection, successful sends and a user-confirmed receiving view are different states. See the [OBS queue reference](https://github.com/obsproject/obs-studio/blob/33.0.3/plugins/win-dshow/shared-memory-queue.c).

## Limits

A virtual camera can be read by local software. Receiving apps control their own framing, encoding and scaling. The app does not authenticate a remote viewer. A room is a still image and does not track a moving camera. Sudden lighting changes and hand occlusion can hurt recognition. Keep a shortcut available and switch off the meeting camera for privacy.
