# Tech summit presenter notes — technical

Audience: software/AI and machine-vision engineers. First-principles explanation of the selected portable production implementation: coordinate/browser publication + bounded pose reuse + feature ROI + C++ parallel8 input preparation. Older r33 full-frame CVU/boxdecode work is not the current crop-serving path.

## Opening explanation

“We inspect a rotating PCB for an IC and a screw terminal being present or missing. The camera supplies 720p H.264. Modalix performs hardware video decoding, CPU-side geometric preparation and postprocessing, and MLA inference. We combine HSV substrate segmentation, local Canny-supported crop geometry, bounded LK/RANSAC pose reuse, deterministic letterboxing and exact INT8 tiled input packing. We decouple video transport from inference and publish coordinates against an exact decoded-frame fingerprint.”

The central optimisation lesson: **accelerator execution is only one stage; data movement, localisation, transforms and publication can dominate the system.**

# 1. Hardware and software boundaries

| Layer | Actual role |
|---|---|
| Fixed camera | 1280×720 H.264 over RTSP; sees the rotating plate and PCB |
| SiMa Modalix board | Local video decode, image preparation/tracking, MLA inference, postprocessing and result publication |
| Board CPU path | Python, NumPy and OpenCV orchestration/vision; native C++/OpenMP input packing |
| MLA | Executes the compiled neural network through `SimaModelRunner` |
| Host/laptop | Receives and decodes original video, matches inspection metadata to frames, serves the browser/dashboard |
| Browser | Displays separate live/inspection semantics and component findings |
| Offline development tools | Ultralytics training, ONNX export/parity, SiMa ModelSDK compilation/calibration |

### SiMa packages and artefacts worth naming

- **ModelSDK 2.0.0**, compiler image build `Palette_SDK_master_B240`: recorded compiler environment for the selected model.
- **`sima.operations.SimaModelRunner`**: runtime API executing the compiled model on the MLA.
- **`mpk_parser.Parser`**: reads the model package description used to configure the runner.
- **`ev_transforms.transforms`**: SDK reference transforms for quantisation, tessellation and inverse output transforms; our optimised path is checked against the reference.
- **GStreamer**, Python GI and **`simaaidecoder`**: camera graph and hardware decode. Decoder ownership is exclusive; a separate capture graph cannot simultaneously claim it.
- **ELF**, named `yolov8_stage1_mla.elf`: executable compiled-model artefact. The inherited filename is not evidence that the network is YOLOv8.
- **MPK JSON**, named `yolov8_mpk.json`: compiler-generated tensor, layout and transform metadata.
- **`libportable_input.so`**: our native input-packing library. Uses OpenMP; board `libgomp.so.1` is a runtime prerequisite.

The model lineage is YOLO11n. Do not identify a specific silicon SKU, TOPS rating, installed board SDK version, camera sensor or lens from the product family name alone: those details are not established by this package provenance. Compiler version and installed board SDK version are different facts.

The current production path calls the runner directly after software/native crop preparation. Do not describe the historical `simaaiprocesscvu → simaaiprocessmla → simaaiboxdecode → encoder` graph as the selected path.

# 2. Building the detector

## 2.1 Define observable classes

Fixed class order:

| ID | Stored label | Meaning |
|---|---|---|
| 0 | `IC_Fail` | IC missing |
| 1 | `Terminal_pass` | Screw terminal present |
| 2 | `IC_Pass` | IC present |
| 3 | `Terminal_Fail` | Screw terminal missing |

The missing classes describe the visible empty site/footprint. This is not a rule that says “no present detection implies absent.” Failure to locate an object can also mean poor imaging or insufficient confidence.

No solder-quality or electrical-function inference is claimed.

## 2.2 Data, annotations and augmentation

The crop-training preparation contained **90 reviewed original parents**, producing **450 prepared 1280-square images and 900 boxes**: the base plus four derived variants per parent. Variants included 180° rotation, exposure change, mild contained rotation/scale and mild model-space blur. Boxes move with geometry; the preparation guards against clipping or dropping them.

The actual candidate completed **100 epochs**; the recorded deployed export derives from the final `last.pt`, not an assumed best-validation checkpoint.

Key principles:

- Training and serving must share crop, colour, resize, padding and normalisation semantics.
- Augmented siblings do not constitute independent validation specimens.
- Split by specimen/session where possible, not adjacent frames.
- Do not add the same augmentation twice to an already baked augmented pool.
- The selected preprocessing does not include CLAHE or sharpening.

The historical reviewed evaluation set overlaps source recording groups with training. Its results are diagnostic, not an independent production qualification.

## 2.3 Export and graph boundary

Export the detector to ONNX, expose the **six raw detection heads**, and numerically compare the cut graph against the reference.

At input 1280×1280:

- Three box heads: `[1,64,160,160]`, `[1,64,80,80]`, `[1,64,40,40]` in exported NCHW form.
- Three class heads: corresponding grids with four class channels.
- Strides: **8, 16, 32**.
- Box channels: **four sides × sixteen DFL bins**.
- Class channels are raw logits, despite some historical names implying probabilities.

The runtime reconstructs boxes and class scores outside the accelerator graph. The selected export's recorded three-input FP32 raw/fused comparison had maximum box-coordinate error about **0.000244 model pixels**, with score differences around **1.4×10⁻⁷**. That checks export surgery, not INT8 equivalence.

## 2.4 Quantise and compile

ModelSDK targets the gen2 MLA with **INT8** execution. The selected compilation used **90 real preprocessed base TRAIN views** for calibration, not random augmented copies or validation/test images.

Calibration estimates useful numerical ranges. It is not retraining, and compact arithmetic can alter scores or localisation. We test the compiled model on actual MLA hardware rather than assuming all FP32 predictions survive quantisation.

The MPK defines the physical input/output contract. Logical shape and physical tile shape are not interchangeable.

## 2.5 Package reproducibly

The selected production release is `portable-vision-production-20261116-r2`. The clone-only portable payload includes model artefacts, native source/library, runtime, provenance and offline host dependencies. The host uses Python 3.11; platform Python, OS facilities and board SDK remain prerequisites.

Manifest, model and library hashes identify what actually runs. Native ABI/layout checks and preparation parity run before camera start. A package marked “production” is an owner-selected operational baseline, not an independent accuracy or all-day soak certification.

# 3. Live input and scheduling

## 3.1 Receive and decode

The camera sends RTSP/H.264. The compressed stream branches into:

1. Original video forwarded to the host independently of model work.
2. Hardware decoding on Modalix, with a latest-only appsink feeding inspection.

The inspection worker accepts **1280×720 NV12**: 1,382,400 bytes per frame. NV12 is converted to BGR for the OpenCV path.

The queue is intentionally latest-only. When the model path is slower than camera acquisition, obsolete frames are discarded rather than inspected late. This preserves freshness but does not inspect every frame or guarantee one decision per distinct physical part.

# 4. Preprocessing in detail

## 4.1 HSV colour segmentation supplies a substrate seed

**Principle:** exploit a reliable, cheap visual cue to constrain the harder geometric problem.

Convert BGR to OpenCV HSV and apply `inRange`:

- Lower: **[90,65,30]**.
- Upper: **[140,255,255]**.

These are OpenCV HSV units, including its 0–179 hue encoding, not hue in degrees. The thresholds are specific to the blue PCB and imaging setup.

Apply **morphological closing with a 15×15 kernel** to group fragmented substrate regions. Extract external contours; use their convex hulls and `minAreaRect` to propose rotated rectangles.

Geometry/evidence filters include:

- Contour area at least 500 pixels.
- Long side 100–300 pixels; short side 25–120 pixels.
- Aspect ratio 1.5–5.0; rectangular area 2,000–25,000 pixels².
- At least 500 original blue-mask pixels and blue coverage at least 15%.

Rank seeds by blue evidence. If a second seed has at least 75% of the leading seed's blue-pixel count, return UNKNOWN instead of arbitrarily selecting one.

This is full-frame seed discovery, not a hand-picked plate sector or annotation-driven crop.

## 4.2 Gaussian smoothing and Canny edge detection refine the extent

**Principle:** colour locates the substrate, but its mask need not include the full component envelope. Nearby structural edges provide additional extent evidence.

In parallel with the colour logic:

1. Convert the source image to grayscale.
2. Apply **5×5 Gaussian blur, σ=1.2** to reduce noisy edge responses.
3. Run **Canny edge detection**, thresholds **30/90**, with **`L2gradient=True`**.

Canny uses gradients to find intensity boundaries, thins edge responses and links weak responses to strong ones through hysteresis. It does not recognise an IC or classify a defect.

The selected implementation computes the edge map from the full image, then restricts the edge points used for crop refinement to the oriented seed neighbourhood: **32 pixels beyond the seed on each local axis**. “Local Canny” here refers to local support selection; it is not a claim that Canny itself is evaluated only inside that ROI.

Require at least **30 local edge pixels**. Fit a minimum-area rectangle to those points **plus the original seed corners**, so refinement cannot simply shrink away the substrate seed. Expand by **16 pixels** for output padding.

Reject a crop extending outside the source image. Colour and geometric checks reduce distraction by the grey plate/bracket, but do not establish universal robustness to other blue objects or arbitrary scenes.

## 4.3 Bounded pose reuse: GFTT → pyramidal LK → RANSAC

**Principle:** successive views are related. Estimate movement cheaply between full localisations, but bound how long and under what conditions that estimate is trusted.

Seed features inside the substrate polygon using **`goodFeaturesToTrack`**, the default Shi–Tomasi-style corner selection:

- `maxCorners=80`
- `qualityLevel=0.01`
- `minDistance=3`
- `blockSize=3`

Production limits feature computation to the detected seed bounding rectangle plus an **8-pixel halo**, using the same polygon mask and parameters. Convert local feature coordinates back into full-frame coordinates.

The halo preserves neighbourhood context. This is a compute ROI for feature seeding, not a rule allowing inspection only in an easy rotation region. Ordered feature-coordinate parity was checked on audited frames.

Tracking uses **pyramidal Lucas–Kanade optical flow** forward and backward:

- Window **21×21**, `maxLevel=3`.
- Forward/backward status must succeed.
- Round-trip error at most **1 pixel**.
- At least **8 good points**, retaining at least **60%** of the tracked set.

Fit **`estimateAffinePartial2D` with RANSAC**: a translation/rotation/uniform-scale estimate, not an arbitrary projective homography. RANSAC helps reject feature correspondences that do not agree with the dominant movement.

Acceptance guards include:

- RANSAC reprojection threshold 2 pixels; inlier ratio at least 75%.
- Median fit error at most 1.5 pixels.
- Step scale 0.95–1.05; rotation magnitude at most 25°; centroid shift at most 80 pixels.
- Continued blue appearance evidence and an in-bounds crop.

Pose reuse requires a positive previous-step interval no greater than **0.25 s**, and full-localisation age below **0.5 s**. The refresh check occurs on the next sampled frame; it is not a hard real-time timer. A failed guard triggers fresh localisation; unsuccessful localisation yields UNKNOWN.

**Critical distinction:** tracking updates crop geometry, not component verdicts. Each accepted crop still goes through the neural network.

## 4.4 Perspective warp and deterministic letterbox

Use the crop quadrilateral to compute `getPerspectiveTransform`, then `warpPerspective` into a native-size rectangular crop.

This normalises the selected rectangle. It does not recover hidden geometry, guarantee semantic orientation or resolve the rectangle's **180° ambiguity**.

Letterbox into **1280×1280**:

- Preserve aspect ratio.
- Resize with **bilinear interpolation (`INTER_LINEAR`)**.
- Centre using deterministic integer rounding.
- Fill borders with **114 in each channel**.

If `M` maps source→crop and `L` maps crop→model, retain `(L M)⁻¹` for mapping predictions back. The explicit matrix also captures actual rounded resize dimensions.

Cropping allocates model input to the PCB rather than background. Upsampling cannot restore optical detail absent from the 720p source.

## 4.5 RGB, normalisation, INT8 quantisation and tessellation

The reference numerical path is:

`uint8 BGR → RGB → float32 /255 → quantise → compiler tile layout`

For this compiler convention:

`q = clip(round(x × scale + zero_point), −128, 127)`

with the corresponding dequantisation:

`x = (q − zero_point) / scale`.

Do not substitute a different library's scale convention without checking the MPK.

There are only 256 possible values for an input byte. We precompute an exact **256-entry lookup table** reproducing the reference normalisation/quantisation result, including its rounding behaviour.

Compiler input tiles are **[1280,64,3]** for logical `[1,1280,1280,3]`; the packed input is **4,915,200 bytes**. Pixels must be placed in compiler tile order, not merely flattened as an ordinary image.

Our native **C++ `parallel8`** path fuses channel order, LUT conversion and physical packing into the output buffer using an eight-worker OpenMP pool. “C++8” is our eight-worker kernel shorthand, not a C++ language-standard name or a verified CPU-core-count claim.

Startup verifies the native library hash, ABI/layout and byte parity against the accepted preparation path. This optimisation does not change resize, padding, model, confidence or crop policy. It is not a zero-copy pipeline: raw extraction, colour conversion and warps still involve memory work.

# 5. MLA execution and decoding

`SimaModelRunner.run(packed)` executes the compiled ELF and returns packed output bytes.

The selected output contract is **2,688,000 bytes**. Unpacking must respect per-head tiling, channel blocks and padding. The four logical class channels occupy a physically padded channel block; logical tensor depth is not physical stride.

### Class-first sparse DFL decoding

1. Read/dequantise class logits and apply **sigmoid**.
2. Identify anchors with any class score at least **0.05**.
3. Unpack/dequantise box values only for those anchors.
4. For each box side, apply **softmax over 16 DFL bins** and compute the expected distance.
5. Combine distances with grid-centre coordinates and stride to reconstruct boxes.

DFL means **Distribution Focal Loss** in the model's training formulation; inference reconstructs distances from the learned bin distributions. We are not computing a training loss live.

Rejecting low-score anchors before expensive box decoding avoids work without changing the accepted score criterion. It is not a learned shortcut or approximate early exit.

Choose each anchor's highest-scoring class and apply **class-aware non-maximum suppression**, **IoU threshold 0.45**. The worker retains at most **100 detections** per inspection.

The **0.05 confidence threshold** is the selected diagnostic operating point, not “95% certainty” or an independently optimised production acceptance threshold.

# 6. Reverse geometry, publication and host findings

Transform each model-space box's four corners through `(L M)⁻¹`. A model-axis-aligned box generally becomes a quadrilateral in the source view.

Production skips board-side overlay drawing and per-inspection JPEG writes. An asynchronous latest-only publisher hashes raw decoded **NV12** and sends metadata/coordinates separately from the camera video.

The host decodes video and matches the result to an **exact frame hash** before rendering. This avoids assuming missing native decoder PTS is trustworthy and avoids painting an old detection on current video. Unmatched/stale evidence must not become a fresh overlay or pass.

SHA-256 identifies matching pixel content; it is not a physical capture timestamp or an end-to-end latency measurement.

The dashboard reports per-component findings:

- Present evidence only → **Present**.
- Missing evidence only → **Missing**.
- Both classes for the component → **Conflicting**.
- No usable evidence → **Unknown**.

The board returns detections; host/UI policy interprets them. This is not a qualified automatic reject/PLC policy, a tracked part-level decision, or an electrical functional test.

# 7. Performance: the iterative optimisation story

## 7.1 From about 1.5 to about 15 inspections per second

**Speaking version:** “Our first working crop-aware path managed about 1.5 inspections a second. Profiling showed the neural network itself was only taking about four milliseconds: most time was outside the accelerator. We improved the representation and movement of data, avoided decoding predictions we would discard, moved image rendering off the board, reused checked geometry, and reduced wasted feature computation. The final bounded trial reached nearly 16 actual model inspections a second, with independent video still around 30 FPS.”

The changelog records the first working crop worker at **1.51 FPS**, then an independent-video path at **1.69 FPS**. The instrumented starting point for the main optimisation series was **1.65/s**. These are related stages of development, not interchangeable measurements from one controlled benchmark.

| Iteration | Whole-run processing/inspection rate | What changed and why |
|---|---:|---|
| Initial crop-aware worker | **1.51/s** | Working crop → model → overlay/encode path; this early run did not establish successful network delivery |
| Separate video and inspection | **1.69/s** | Original compressed video no longer waits for inspection; smoother viewing, not yet faster inference |
| Instrumented baseline | **1.65/s** | Added per-stage timing to identify actual bottlenecks |
| Optimisation 1 | **2.52/s** | Faster RGB conversion and class-score-gated DFL: avoid box work for anchors below the unchanged threshold |
| Optimisation 2 | **2.98/s** | Exact NumPy lookup-table physical transforms replace general reference operations |
| Optimisation 3 | **5.28/s** | OpenCV LUT kernels replace comparatively slow NumPy indexing |
| Optimisation 4 | **7.80/s** | Compute only the chosen crop method; unpack/decode only qualifying packed box outputs |
| Confirmed optimised snapshot path | **7.99/s** | 60-second confirmation with complete preflight; 479 actual model calls and 9 UNKNOWN iterations |
| Coordinate-only asynchronous publication | **9.33/s** | Stop board-side drawing/JPEG writes; hash/send metadata off the critical path and render on host |
| Add guarded pose reuse | **12.22/s**, then **12.59/s** | LK/RANSAC movement estimates between full localisations; final confirmation had 761 model calls and 8 UNKNOWN iterations |
| Native C++ eight-worker input packing | **13.34/s** | Fuse channel conversion, quantisation LUT and tile packing; paired sequential baseline was 12.44/s |
| Feature-seeding ROI | **15.95/s** | Same corner detector in PCB bounds + halo instead of full-frame computation; final 974/974 iterations ran the model |

**Headline:** roughly **10× higher inspection throughput** from the initial ~1.5/s implementation to ~15–16/s. The instrumented 1.65/s to final 15.95/s ratio is **9.67×**. This was whole-pipeline optimisation, not a tenfold speedup of the neural network.

Some intermediate rates include UNKNOWN iterations that skip model execution. Where exact actual-model counts are recorded, distinguish them from total processing iterations. Sequential trials also differ in pose-refresh mix and scene content; no controlled per-change causal speedup or unchanged live accuracy is implied.

## 7.2 Where the milliseconds went

Located-frame stage means from the initial profiling series:

| Work | Baseline | Optimised snapshot path | Explanation |
|---|---:|---:|---|
| Crop selection | 57.34 ms | 42.00 ms | Remove unused experimental crop branches |
| RGB conversion + normalisation + input quantisation/packing, combined | **209.47 ms** | **10.59 ms** | Exact LUT operations avoid the separate float-image path |
| MLA execution | **3.75 ms** | **4.12 ms** | Network unchanged; model execution was not the dominant cost |
| Output unpack/dequantisation + DFL, combined | **246.46 ms** | **13.52 ms** | Class-first sparse packed decoding avoids irrelevant box work |
| Board JPEG write | 22.20 ms | 31.13 ms | Still expensive at this stage; later removed from board inspection path |

Combined boundaries matter: a stage reported as approximately zero was fused into another stage, not performed for free. These selected means are not a complete latency budget and must not be summed into a claimed camera-to-display latency.

The coordinate/pose stage then revealed the next bottleneck: tracked located frames averaged **54.0 ms** processing, while full-refresh located frames averaged **165.4 ms**. Their pose stages averaged **23.5 ms** and **134.8 ms**, respectively. That motivated reducing full-refresh feature-seeding work.

Native input packing subsequently reduced its live stage **8.92 → 3.81 ms** and mean frame processing **69.51 → 63.08 ms** in its own sequential comparison. Feature ROI reduced live full-refresh feature seeding **93.03 → 4.31 ms**, while full localisation itself remained about **42–43 ms**.

## 7.3 Timing versus latency: what we actually measured

- **Stage execution time:** measured in milliseconds within the worker; useful for identifying bottlenecks.
- **Worker processing time:** sampled-image processing through the worker's result path. It excludes some acquisition, transport and display work, and asynchronous publication happens separately.
- **Whole-run throughput:** completed iterations or actual model calls divided by run duration, including startup/shutdown. Not the same as a per-frame latency distribution.
- **Video arrival gaps:** receiver timing/jitter, not camera-to-display delay.
- **Physical end-to-end latency:** exposure/capture → transport → inspection → rendered result. **Not measured by the recorded trials.**

For intuition, 1.65/s corresponds to about **606 ms per completed iteration on average**, and 15.95/s to about **63 ms per actual inspection on average**. These are **reciprocal throughput figures**, not measured 606→63 ms optical latency. Do not present the latter as a camera-to-screen improvement.

**Safe answer to “what is your latency?”:** “We have stage timings and approximately 15–16 inspections per second in bounded live tests. Model execution is around four milliseconds, with additional image-processing work. We have not yet measured physical camera-to-display latency.”

## 7.4 Final measurements and their interpretation

| Observation | Correct interpretation |
|---|---|
| Final feature-ROI trial: 974 actual model calls / 61.05 s = **15.95 inspections/s** | Short-run end-to-end inspection throughput, including startup/shutdown in the denominator |
| Same trial: **30.03 host-decoded video FPS** | Independent video path, not model inspection rate |
| Same trial: **974/974 exact frame matches at arrival** | Matching evidence for that run, not a universal no-drop guarantee |
| Selected r2 smoke: **15.09 inspections/s**, **30.06 decoded video FPS**, 468/468 matches | Packaged short-run verification |
| Native input stage: roughly **8.92 → 3.81 ms** in its comparison | Stage improvement; not total system latency |
| Full-refresh feature seeding: roughly **93 → 4.3 ms** live | Removes wasted feature-search area, not all localisation cost |
| Full localisation remained about **42–43 ms** | Periodic rediscovery remains significant |
| Compiled replay MLA mean about **3.80 ms** | Isolated model execution, not sustained end-to-end throughput |

The comparisons were bounded and some were sequential rotating scenes, not controlled identical-frame trials. Do not add their speedups together or promise the same result for a different scene.

Optimisation sequence to explain: separate video/inference → remove redundant transform work → class-first sparse decoding → move drawing/JPEG work off the board → bounded pose reuse → fused native packing → restrict feature computation to relevant pixels.

# 8. Accuracy and qualification: be exact when challenged

Historical reviewed crop diagnostic, fixed confidence 0.05 / NMS 0.45 / matching IoU 0.50:

- **FP32:** 59 TP / 3 FP / 3 FN over 62 reviewed boxes.
- **Compiled replay:** 58 TP / 3 FP / 4 FN; precision **95.08%**, recall **93.55%**.
- Crop coverage: **31/32** historical source views; the unlocated source is not a pass.

These are box-level results on correlated historical data, conditional on the located evaluation inputs. They are **not** independent-part production accuracy, live system false-accept/false-reject rates or all-day qualification.

Quantisation caused a real sensitivity issue: one missing-terminal prediction above threshold in FP32 fell below the unchanged threshold in compiled execution. Other differences involved box overlap near the scoring boundary. Thus exact input-byte parity does not mean INT8 predictions equal FP32 predictions.

A deployment qualification would need independent specimens/sessions, rotation and lighting coverage, fault-specific false-accept/false-reject criteria, part-level aggregation, physical latency measurement and prolonged recovery/soak testing. These are requirements to establish, not completed claims.

Individual selected sessions are bounded to a maximum of **300 seconds**. The opt-in summit renewal supervisor has offline tests but is not evidence of qualified continuous board operation. Actual Mac/board acceptance is separately recorded as pending in the current documentation.

# 9. Technical applications discussion

The reusable architecture is not a universal detector. The task-specific layers change:

| Application | Likely technical focus |
|---|---|
| Assembly completeness and orientation | Detection/classification, geometric alignment, variant handling |
| Surface defects on metal/plastic/textile | Controlled illumination, segmentation or anomaly detection, defect-size resolution |
| Packaging labels and date codes | Detection + OCR/barcodes + deterministic content/format checks |
| Dimensional inspection | Calibrated optics, metrology, distortion correction, often telecentric imaging |
| Seal or adhesive bead inspection | Segmentation/continuity/width checks, suitable lighting and possibly 3D |
| Food/agricultural grading | Colour/shape/texture classification, spectral sensing where RGB is insufficient |
| Pharmaceutical pack checks | Presence/OCR/traceability plus application-specific validation controls |
| Robot guidance and picking | Pose estimation, depth/3D and camera-to-robot calibration |

These are prevalent machine-vision use cases we can propose building, not implemented functions of this demo. Customer-specific integration may add PLC triggers, encoders, reject timing, MES records or safety controls. A display queue that intentionally drops old frames is not automatically an appropriate per-part traceability architecture.

**Useful discovery questions:** minimum defect size? field of view? exposure budget? line speed? trigger/part identity? reflective materials? product variants? acceptable false accepts/rejects? evidence retention? available good/bad specimens? RGB sufficient or different sensing needed?

# 10. Fast answers

**Why classical CV and a neural network?** Geometry and appearance priors cheaply stabilise the input; the model handles the component-state recognition. Different tools solve different uncertainty.

**Why not just track the classifications?** Reliable motion does not establish current component evidence. We track pose, then rerun inspection.

**Why optimise preparation when the MLA is fast?** A few milliseconds of model execution can sit behind tens of milliseconds of colour/geometry/memory work. Profile the whole path.

**Why fingerprint instead of timestamp-only matching?** The decoder path can lack useful PTS. Exact decoded pixel identity provides a matching contract without guessing a time offset.

**Why not call the whole system 30 FPS?** That is the independent video decode rate. The measured model inspection rate is about 15–16/s in bounded tests.

**Is the edge detector deciding whether a component is missing?** No. Canny supports crop extent. The neural detector predicts present/missing classes.

## Preprocessing teaching companion

For a step-by-step explanation of every selected preprocessing operation, its terminology, examples and measured versus untested alternatives, see [Preprocessing from first principles](summit-preprocessing-deep-dive.md).

For the remaining stages and terminology—hardware, training, export, compilation, inference, decoding, transport, display, deployment and evaluation—see [The rest of the system, from first principles](summit-system-deep-dive.md).

## Source anchors

Selected frozen code and provenance take precedence over historical architecture examples:

- `deployment/portable-v1/runtime/launcher/latest_frame_stream.py`: actual stage order and runner.
- `deployment/portable-v1/runtime/launcher/fast_crop_inference.py`: selected crop and fast tensor/DFL operations.
- `deployment/portable-v1/runtime/launcher/pcb_pose_tracker.py`: feature ROI, LK and RANSAC guards.
- `tools/analysis/portable_hybrid_crop.py`, `portable_canny_crop.py`: crop policy and geometry helpers; frozen copies are packaged for runtime.
- `runtime/launcher/crop_geometry.py`: letterbox, reverse mapping and NMS.
- `runtime/launcher/native/fused_input.cpp`: native packing implementation.
- `deployment/portable-v1/provenance/export-lineage.json`, `compilation.json`: selected export and compiler lineage.
- `frontend/app.js`, `renderFindings`: present/missing/conflict display policy.
- [Production release](../operations/production-pipeline-20261116.md), [current evidence](../operations/status.md), [non-technical notes](summit-presenter-nontechnical.md).
- [Profiling stages and iterations](../operations/latest-frame-performance-20261116.md), [coordinate/pose comparison](../operations/coordinate-browser-pose-20261116.md), [native packing comparison](../operations/cpp-input-fusion-20261116.md), [feature ROI comparison](../operations/tracker-feature-roi-20261116.md).
- [Changelog](../CHANGELOG.md): 2026-11-16 crop streaming, multirate video, profiling, coordinate/pose, C++ fusion and feature-ROI entries.
