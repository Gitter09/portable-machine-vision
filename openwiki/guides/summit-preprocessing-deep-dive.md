# Preprocessing, from first principles — the complete presenter’s guide

This guide explains the **selected portable production path**: blue-substrate/local-Canny localisation, bounded pose reuse, native crop, 1280-square letterbox, and exact INT8 tiled input preparation on Modalix.

It is written to give you three levels of explanation: the everyday meaning, the actual algorithm, and the trade-offs. Numerical settings describe this implementation, not universally correct machine-vision settings.

## How to read the reasons and alternatives

- **Implemented:** confirmed by the selected runtime or its frozen helpers.
- **Measured decision:** an existing experiment directly compares the options.
- **Engineering trade-off:** explains how an alternative differs, but is **not** evidence that we tested or rejected it for that reason.
- **Reason not recorded:** where the record establishes a setting but not why that exact number was chosen, this guide says so. We must not manufacture your decision history.

“Why didn’t we use X?” sometimes has a measured answer. For untested options, the honest answer is: “X is an alternative, with these trade-offs; our deployed implementation uses Y, and we have not established that X would be worse.”

# 1. What preprocessing is actually trying to accomplish

A camera sees a scene. A neural network receives a fixed arrangement of numbers. These are not the same thing.

Between them, we must answer:

1. Which recent camera image should we inspect?
2. Where is the PCB inside it?
3. How much surrounding area must we retain so components are not clipped?
4. How can we present a consistently oriented and sized view?
5. How do we express its colours and intensities in the model’s numerical convention?
6. How must those values be arranged in memory for the accelerator?

**Preprocessing** means preparing observations before model inference. Here it includes geometric localisation and tracking as well as pixel/numerical transformations. **Inference** means executing the already-trained model. **Postprocessing** means interpreting its output. Canny belongs to localisation; sigmoid, DFL decoding and NMS belong to postprocessing, not input preprocessing.

**Explain it to anyone:** “Before asking the AI a question, we find the right subject, frame it consistently, and translate the picture into the exact numerical language the AI hardware expects.”

This does not mean making the image look more attractive to a human. Sharpening, saturation boosts and dramatic contrast can make a display look clearer while making a model’s input less familiar or less truthful.

## The full route

```text
Camera H.264 stream
  → hardware decode to NV12
  → choose a recent frame
  → NV12 to BGR colour image
  → locate PCB, or reuse a checked recent pose
      full localisation:
        HSV blue mask → close gaps → contours/hull → rotated seed rectangle
        grayscale → Gaussian blur → Canny edge map
        seed-local edge support → refined padded crop rectangle
      pose reuse:
        Shi–Tomasi features → forward/backward LK → RANSAC motion → guards
  → warp original colour pixels into a rectangular crop
  → resize without stretching + pad to 1280×1280
  → BGR to RGB semantics
  → /255 normalisation semantics
  → INT8 quantisation via exact lookup table
  → compiler-specific tile packing
  → MLA inference
```

The last four operations are fused in the production native input packer; this list describes their meaning, not four separate intermediate images.

# 2. Start with a pixel, a channel and a coordinate

A **pixel** is one sample on an image grid. Its coordinate `(x,y)` means column and row, normally measured from the top-left. Moving right increases x; moving down increases y.

A **channel** is one value attached to each pixel. A colour image commonly has three channels. With **8-bit unsigned** values, each channel can hold an integer from 0 to 255: 256 possibilities.

**RGB** stores red, green and blue values. **BGR** stores the same three values in blue, green, red order. They are storage conventions, not different scenes.

For a red pixel:

- RGB representation: approximately `[255,0,0]`.
- BGR representation: approximately `[0,0,255]`.

Confusing them makes a red object appear blue to the model even if every byte is otherwise valid.

An **image shape** such as `720×1280×3` means height, width and channel count in our OpenCV arrays. A **tensor** is a numerical array with a specified set of dimensions; an image is one kind of tensor. A **batch dimension** lets a model represent several images together; `[1,1280,1280,3]` contains one image.

**Explain it to anyone:** “The picture is a spreadsheet. Each location has colour numbers. Preprocessing changes which cells we use, where we put them, and how we write those numbers.”

# 3. Decode the camera stream and select a recent frame

## 3.1 H.264, RTSP and decoding

**H.264** is a compressed video representation. It does not simply transmit a complete RGB photograph for every frame; it can describe changes and reuse information across time. **RTSP** is the session/control protocol used to obtain the camera stream; the media transport and codec are separate concepts.

A **decoder** reconstructs picture samples from compressed video. Modalix’s hardware decoder produces **1280×720 NV12** for this pipeline.

Decoding is not defect detection. It merely reconstructs the input picture.

### Why keep original video independent?

The compressed stream also goes to the host for display. This branch does not wait for crop/model processing. A slower inspection path therefore need not make the camera view equally slow.

**Alternative:** serially inspect, annotate, encode and display every image. The early crop-aware path did this kind of coupled work and ran at about 1.5 inspections/s. Separating the viewing path improved the viewing experience; it did not itself make the model run ten times faster.

## 3.2 Latest-only sampling

A **queue** is a waiting line of images. If the camera provides 30 frames/s and inspection handles 15/s, processing every image in order creates a backlog growing by roughly 15 images every second.

Our bounded latest-only path discards obsolete waiting images and takes a recent sample when ready.

**Why:** old-but-correct observations can be inappropriate for a live demonstration of a moving object.

**Alternatives and trade-offs:**

- **FIFO, every frame:** preserves order but needs enough throughput or backpressure to prevent growing delay.
- **Fixed subsampling:** inspect every second or third frame; simple, but not automatically adaptive to variable processing time.
- **Hardware-triggered per-part capture:** often better for manufacturing traceability, but requires a part identity/trigger scheme and line integration.
- **Multiple workers:** may improve throughput, but needs ordering, resource and shared-decoder design; not a drop-in assumption.

Latest-only is selected for freshness. It does **not** establish that every distinct part on a production conveyor will be inspected.

# 4. Convert NV12 into a usable colour image

## What NV12 means

NV12 separates **luma**, a brightness-like signal called Y, from **chroma**, the colour-difference signals U and V. It uses **4:2:0 chroma subsampling**: each 2×2 block has four Y samples but shares one U and one V sample.

For 1280×720:

- Y plane: `1280×720 = 921,600` bytes.
- Interleaved UV plane: `1280×360 = 460,800` bytes.
- Total: **1,382,400 bytes**.

This is smaller than three full 8-bit channels, which would need 2,764,800 bytes at that resolution. Chroma subsampling trades colour detail for efficiency; converting it back to BGR does not recover original full-resolution colour information.

The worker uses OpenCV’s **`COLOR_YUV2BGR_NV12`** conversion. It interprets the planes and produces a three-channel BGR image for downstream OpenCV operations.

**Why:** our colour masks, warps and input-preparation interfaces are defined on that representation.

**Alternatives:** process Y directly for grayscale operations; derive masks in a YUV colour space; use hardware colour conversion; fuse colour conversion into later work. These are reasonable engineering possibilities, not recorded rejected alternatives. They would need numerical, geometry and performance checks before replacing the selected path.

**Explain it to anyone:** “The camera video stores brightness and colour economically. We turn that into the ordinary colour picture our image-processing steps know how to work with.”

# 5. Find the PCB by its blue substrate: HSV segmentation

## 5.1 Why localisation needs an identity cue

The scene contains the PCB, components, a plate and a mounting bracket. Many objects have edges and rectangular shapes. A rectangle alone does not tell us which object is the PCB.

Our first cue is the **blue substrate**: the board material/surface visible around the components. This is a product-specific appearance assumption, not general semantic recognition of all circuit boards.

## 5.2 HSV: hue, saturation, value

**HSV** is another way to describe colour:

- **Hue:** which colour family—red, green, blue.
- **Saturation:** how colourful versus grey the pixel is.
- **Value:** a brightness-related quantity, based on the largest RGB component.

It is not a perfect physical model of light or a guarantee of illumination invariance. It is a convenient coordinate system for colour selection.

A blue object can get darker without immediately becoming a different hue. Separating hue from saturation/value makes a blue-range test easier to express than a collection of raw BGR inequalities.

### What we implement

Convert BGR to HSV and run **`inRange`** between:

- Lower: **H=90, S=65, V=30**.
- Upper: **H=140, S=255, V=255**.

OpenCV’s 8-bit hue uses approximately **0–179**, not 0–360 degrees. These numbers must not be described as degree values.

A pixel passes only if all three channels fall inside the allowed range.

## 5.3 Binary masks and segmentation

A **mask** is an image of selections. A **binary mask** has two states: selected or not selected. OpenCV commonly represents them as 255 and 0.

**Segmentation** means assigning image locations to groups. This step segments likely blue-substrate pixels; it does not segment the IC or terminal.

The mask is a working map for geometry. **We do not paint non-blue regions black in the image sent to the detector.** The detector later sees a crop of the original colour pixels, including the non-blue components.

**Explain it to anyone:** “Imagine highlighting all pixels that look like our blue board. The highlight helps us find it; it does not erase everything else from the AI’s picture.”

## Alternatives and why they are not the selected method

- **Raw RGB/BGR thresholds:** possible; colour and brightness are more intertwined in those coordinates. No selected-path comparison establishes that HSV is universally superior.
- **Lab colour space:** separates lightness from two colour-opponent axes; potentially useful, but no recorded head-to-head selection here.
- **Learned PCB detector/segmenter:** can learn more than colour and may generalise to other board colours. It requires an additional model/data/validation path and execution budget. Not demonstrated as inferior; simply not selected or benchmarked here.
- **Fiducials:** deliberately recognisable marks such as ArUco/AprilTag patterns or known board reference marks. They can provide identity and orientation, but require suitable visible markers or a known reference design. Not used in this demo.
- **Fixed image coordinates:** cheap if position is fixed; unsuitable as the sole board-location description throughout this rotating scene.

**Recorded history:** the chosen HSV bounds were inherited from earlier colour experiments, not derived from the reviewed target polygons in the hybrid comparison. The record does not establish a universal optimum for these exact values.

## What can break it?

Different PCB colours, blue distractors, glare that washes blue towards white, deep shadows, changed white balance or camera response, severe blur, and multiple plausible boards. A saturation floor excludes grey material but may also exclude highlights on the actual board. The thresholds express a compromise for this setup.

# 6. Join fragmented substrate regions: morphological closing

Components and traces interrupt visible blue areas. A raw mask can contain multiple nearby patches belonging to one PCB.

## The jargon

**Mathematical morphology** is a family of operations that manipulate shapes in masks.

A **kernel** or **structuring element** is a small pattern moved across an image. Here it is a **15×15 square of ones**. It is a neighbourhood definition, not a learned neural-network filter.

- **Dilation:** expands selected regions into nearby locations. For a binary mask, a location becomes selected if the neighbourhood contains suitable selected pixels.
- **Erosion:** contracts selected regions; the neighbourhood must fit within the selection.
- **Closing:** dilation followed by erosion, using the structuring element. It can join nearby fragments and fill small gaps while pulling back some of the initial expansion.
- **Opening:** erosion followed by dilation. Often useful for removing small isolated selections, but can remove thin legitimate structure or split regions.

Closing is not “restore the actual PCB perfectly.” Its effect depends on shape, gap width and neighbourhood.

## Why we use it

A group of separated blue islands should produce one candidate board region. Closing connects sufficiently close substrate patches so contour extraction can describe their common extent.

Importantly, later blue-pixel evidence is measured using the **original blue mask**, not merely the expanded/closed mask. We do not count artificially bridged pixels as real blue observations.

**Explain it to anyone:** “The highlighting may be broken up by components. We temporarily bridge small gaps so we can recognise one overall patch instead of lots of unrelated islands.”

## Alternatives

- **No closing:** avoids merging separate objects, but fragmentation may prevent a useful board proposal.
- **Larger/smaller kernel:** larger joins bigger gaps but can join unrelated objects; smaller preserves separation but may fail to group the substrate.
- **Connected-component clustering by distance:** explicitly group nearby mask regions; needs a grouping rule and implementation.
- **Opening before closing:** may suppress isolated noise but can remove real small blue evidence.
- **Learned segmentation:** different data/compute requirements.

The selected 15×15 kernel is recorded policy. A controlled optimisation establishing it as the best possible kernel is not recorded.

# 7. Turn mask regions into plausible board rectangles

## 7.1 Contours

A **contour** is a sequence of boundary points around a region. `findContours` with **`RETR_EXTERNAL`** retrieves outer boundaries rather than all nested boundaries. **`CHAIN_APPROX_SIMPLE`** compresses redundant points along straight boundary segments.

We are interested in candidate outer substrate groups, not every little internal hole.

Contours with area below **500 source pixels²** are discarded at this stage.

## 7.2 Convex hull

A **convex** shape has no inward dents: the straight line between any two points inside stays inside. The **convex hull** is the smallest convex envelope enclosing the contour.

**Analogy:** stretch a rubber band around nails placed along the selected region. The band bridges inward notches.

Why here? Missing blue areas underneath components should not force the geometric envelope to follow every indentation. The hull is an envelope, not a precise board outline.

## 7.3 Minimum-area rotated rectangle

`minAreaRect` finds an enclosing rectangle whose orientation is allowed to rotate, minimising rectangular area.

An **axis-aligned bounding box** cannot rotate; it must remain parallel to the picture edges. A diagonally oriented board occupies a much larger axis-aligned box with more background.

A **quadrilateral**, often shortened to **quad**, is a four-corner polygon. We store rectangle corners as quads because later tracking/coordinate transforms operate on points.

## 7.4 Plausibility filters

The candidate seed rectangle must satisfy:

| Test | Selected requirement | What it guards against |
|---|---|---|
| Long side | 100–300 source pixels | Implausibly small/large objects |
| Short side | 25–120 source pixels | Thin blue lines or oversized regions |
| Aspect ratio | 1.5–5.0 | Shapes inconsistent with this board envelope |
| Rectangle area | 2,000–25,000 pixels² | Another size check combining both dimensions |
| Real blue pixels inside rectangle | At least 500 | Too little actual colour evidence |
| Blue fraction | At least 15% | A mostly unrelated rectangle containing a few blue pixels |

**Aspect ratio** is long side divided by short side. **Area** is long side times short side for this rectangle. **Blue fraction** is the number of original blue-mask pixels inside the candidate divided by the number of pixels inside it.

These are **source-pixel assumptions**, so changing camera distance or resolution can invalidate them even if the physical board is unchanged.

## 7.5 Ranking and ambiguity

Sort candidates by actual blue-pixel count. If the runner-up has at least **75%** of the leading candidate’s count, return **UNKNOWN**.

The logic is not “75% confidence.” It is an ambiguity rule comparing two candidates’ support. Large support in a second object means we should not force a unique identification.

UNKNOWN means this stage did not establish a trustworthy location. It does not mean a component is missing, and it does not mean the part passed.

## Alternatives

- **Always pick the strongest:** more outputs, but can hide genuine multi-object ambiguity.
- **Exact known dimensions:** stronger prior, less tolerant of perspective/scale changes.
- **Track-first or nearest previous position ranking:** uses temporal information but can preserve a wrong association. Our separate tracker has explicit guards and bounded lifetime.
- **Template matching:** compare against a stored appearance; sensitive to rotation, scale, lighting and component-state variation unless handled explicitly.
- **Contour approximation to a four-sided polygon:** may describe the boundary more tightly, but blue fragments need not form the PCB’s actual four sides.

The range filters and ambiguity policy are implemented choices, not a probability model. Their exact numerical optimum is not established.

# 8. Find supporting boundaries: grayscale, Gaussian blur and Canny

The blue seed identifies likely substrate, but components can project beyond its visible colour envelope. The crop must retain those components too.

## 8.1 Grayscale

**Grayscale** represents each pixel with one brightness-like value. OpenCV’s BGR-to-gray conversion weights channels rather than simply retaining one of them.

We use grayscale for intensity-boundary detection. This is separate from the HSV colour branch. We do not replace the model’s colour image with grayscale.

**Alternative:** compute colour-channel edges. That could capture equal-brightness colour transitions but needs a definition of how to combine them. Not the selected implementation.

## 8.2 Gaussian blur

A **Gaussian blur** replaces a sample with a weighted combination of nearby samples. Nearby positions get larger weights; distant positions get smaller weights according to a bell-shaped Gaussian profile.

Our settings:

- Kernel: **5×5**.
- Standard deviation, **sigma: 1.2 pixels**.

Sigma controls how spread out the weights are. The 5×5 kernel bounds the neighbourhood evaluated. These two parameters are related but not interchangeable.

Why before edges? Differencing neighbouring values amplifies rapid small fluctuations. Noise and fine texture can produce many edges unrelated to the useful outer extent. Smoothing trades some small-detail sensitivity for a less noisy edge map.

**Alternatives:**

- **No blur:** preserves fine boundaries but produces more noise responses.
- **Box blur:** equal neighbourhood weights, simpler weighting but different smoothing behaviour.
- **Median filter:** replaces a value with a local median; useful for impulse-like noise, but different edge/texture behaviour.
- **Bilateral filter:** attempts to smooth within similar-intensity regions while preserving discontinuities, at additional computation/parameter cost.

The selected settings are recorded. A full filter-family comparison is not recorded.

## 8.3 Canny edge detection, unpacked

An **edge** is a rapid image-intensity change. It is not automatically a physical object boundary. Shadows, printing, texture, glare and internal components also create edges.

Canny is an **edge detector**, not a PCB detector or a defect classifier. Conceptually:

1. Estimate intensity change in horizontal and vertical directions: **gradients**.
2. Compute edge strength and direction.
3. Keep local peaks across the edge direction: **non-maximum suppression**. This thins broad responses into narrow edge traces.
4. Apply two thresholds: strong and weak edge candidates.
5. Keep weak candidates connected to sufficiently strong evidence: **hysteresis linking**.

Our call uses **low/high thresholds 30/90** and **`L2gradient=True`**.

**L2 magnitude** is approximately `sqrt(Gx² + Gy²)`, where Gx and Gy are directional gradient values. An L1 alternative uses `abs(Gx)+abs(Gy)`. They produce different strengths; switching the norm without revisiting thresholds is not a guaranteed equivalent change.

The thresholds apply to gradient strength, not directly to the original pixel’s brightness. They do not mean “keep pixels brighter than 90.”

**Hysteresis analogy:** a strong edge is a confirmed section of a trail; a weaker continuation may be retained if connected to that trail. Isolated weak traces are discarded.

## Why not Canny alone? We actually tested that

On **42 reviewed development images**:

| Crop method | Preserved target regions | Wrong/clipped | UNKNOWN |
|---|---:|---:|---:|
| Canny-only strongest tested configuration | 28/42 | 14 | 0 |
| Canny candidates, then colour-gated | 28/42 | 0 | 14 |
| Grouped colour seed only | 40/42 | 2 | 0 |
| Colour seed + local Canny extent | **42/42** | **0** | **0** |

Canny-only frequently selected the mounting bracket. It had legitimate edges and plausible geometry but was the wrong subject. Colour gating rejected those mistakes but did not magically create a missing PCB candidate.

Colour-only located the substrate but clipped terminal geometry in the two present views. One retained only **87.25%** of the reviewed terminal area. Adding local edge extent recovered it.

**This is the strongest measured explanation of the hybrid choice:** colour supplies subject evidence; edges supply additional extent. Neither alone solved both requirements in that sample.

These were development images, heavily correlated and with limited present-state coverage. **42/42 crop containment is not 100% deployed inspection accuracy.**

## Other edge alternatives

- **Sobel/Scharr gradients:** measure directional changes; useful building blocks, but need thresholding/linking logic to produce the desired support map.
- **Laplacian:** detects a different kind of intensity change; can be noise-sensitive and still lacks object identity.
- **Hough line detection:** votes for straight lines; might infer a rectangle, but plate/bracket lines remain distractors.
- **Learned boundaries or segmentation:** can use richer semantics, with data/training/compute requirements.

Only the recorded Canny configurations and hybrid variants support a measured rejection claim here. We did not benchmark every edge family.

# 9. Use edges near the seed, not anywhere in the scene

## The local-coordinate idea

The seed may be rotated. We define two perpendicular directions along its long and short sides. These are its **local axes**.

For an edge point, subtract the seed centre and project the displacement onto each axis. A **projection** answers “how far along this direction is the point?” Mathematically it is a dot product with a unit direction vector.

Accept edge points whose projected distances lie within the seed’s half-size plus **32 source pixels** on each local axis. This is a rotated rectangular neighbourhood, not simply a fixed camera-coordinate box.

Require at least **30 accepted edge pixels**.

Then fit a new minimum-area rectangle around:

- the accepted local edge points; and
- all original seed corners.

Including the seed corners prevents the enclosing fit from discarding part of the original seed simply because stronger local edges lie elsewhere.

### A subtle but important implementation fact

We compute grayscale, blur and Canny over the **full source image**. We then select local edge points for fitting.

Thus **local Canny refinement** means local use of edge evidence. It does not mean the selected runtime computes Canny only in a tiny crop. The later feature-detector ROI optimisation is a different operation.

## Padding and bounds

Expand the fitted rectangle by **16 source pixels on every side**. Padding is a safety margin for component extent and nearby context; it is not the same as the later square model-image border.

Reject the result if any crop corner lies outside the source image. This avoids treating fabricated out-of-camera pixels as an observed complete crop.

**Explain it to anyone:** “Once colour tells us where the board is, we inspect the nearby boundaries to make sure we include attached parts. We leave a margin, but refuse a crop that needs a piece of the picture the camera never saw.”

## Alternatives and caveats

- **Use all scene edges:** lets remote bracket/plate structure influence the crop. The hybrid experiment motivates local evidence.
- **Colour-only plus a bigger fixed margin:** could cover more components, but also includes more background and may still fail under changing geometry. Not established as an equally effective tested replacement.
- **Robust fitted outline:** could reject local clutter instead of enclosing all supporting points; not the selected method.
- **Clip to source bounds:** would yield a crop but could conceal missing visual evidence. Current policy returns UNKNOWN instead.
- **Compute Canny inside an ROI:** possible performance experiment, but boundary context must be preserved and result equivalence checked. Not implemented as the selected Canny path.

The local search still may include irrelevant nearby edges. The method does not guarantee a tight semantic PCB boundary. The exact 32/30/16 settings are fixed policy; the record does not establish each as globally optimal.

# 10. Avoid full rediscovery every time: bounded pose tracking

## 10.1 Pose is not a verdict

**Pose**, here, means the 2D placement/orientation/scale estimate used to update crop geometry. It is not a calibrated six-degree-of-freedom 3D pose.

If an object moved slightly, locating it again from scratch wastes a useful fact: its previous position is a strong starting point. But previous position must not become unquestioned truth.

Our tracker reuses geometry for a bounded interval, verifies movement and appearance, and periodically reruns full localisation.

The component classification is **not reused**. Each accepted inspection crop still runs through the model.

## 10.2 Shi–Tomasi “good features to track”

A **feature** is an image location with useful local structure. It is not necessarily a named physical part.

An isolated straight edge is ambiguous: moving along the edge can look much like not moving. A corner or textured point changes in more than one direction and is easier to locate again.

This ambiguity is often called the **aperture problem**: through a small viewing window, motion along a straight line cannot be determined reliably from that line alone.

**Shi–Tomasi** scores local intensity structure using a small matrix built from gradients. Its smaller **eigenvalue** measures how much intensity variation exists in the less-informative direction. A large smaller eigenvalue means the patch has useful variation in both directions.

You do not need to teach eigenvalue algebra to a visitor. Say: “We choose small patterns that have recognisable structure in more than one direction, rather than trying to follow a featureless patch or one long straight line.”

Our `goodFeaturesToTrack` settings:

- At most **80 corners**.
- `qualityLevel=0.01`: retain corners above a relative quality threshold compared with the strongest response; not 1% correctness.
- `minDistance=3`: prevent selected corners being packed too closely together, in pixels.
- `blockSize=3`: neighbourhood for the corner statistics.
- Mask: the substrate seed polygon.
- Need at least **8** features to seed tracker state.

The polygon mask prevents feature selection from depending on the remote plate or bracket.

## 10.3 Feature ROI plus an eight-pixel halo

**ROI** means **region of interest**: a subregion where computation is performed.

We already know the seed polygon. Its axis-aligned bounding rectangle plus an **8-pixel halo** becomes the region evaluated for feature detection. The original polygon mask is retained inside it. Detected local coordinates are translated back to full-frame coordinates.

The **halo** is extra context around the nominal region. Neighbourhood filters and local-maximum tests need surrounding pixels. Cutting exactly at the boundary could change results even inside the desired region.

This optimisation changes **where feature computation runs**, not the allowed board positions, corner count or tracking confidence thresholds.

**Measured reason:** full-refresh feature seeding dropped from roughly **93 to 4.3 ms** live. Ordered corner coordinates matched the full-frame method on audited frames. That is evidence of equivalence on those tests, not a proof for every possible image.

**Alternatives:** fewer corners, lower-quality features, relaxed refreshes or image downsampling could reduce work, but would change information/behaviour. The selected change avoids those adjustments. An ROI without adequate context can change filtering results. A full-frame computation is simpler but was measured to waste time outside the useful region.

## 10.4 Pyramidal Lucas–Kanade optical flow

**Optical flow** estimates apparent image motion between pictures. It is apparent motion, not automatically true 3D motion or an object identity guarantee.

**Lucas–Kanade (LK)** searches for a small displacement making one local patch resemble the corresponding patch in the next image. It assumes local appearance changes are compatible with that movement. In the usual first-principles derivation, brightness is approximately conserved as a point moves, and neighbouring samples support a common displacement.

A **window** provides multiple pixel constraints, since one pixel alone cannot reliably determine two-dimensional movement.

A **pyramid** represents the image at progressively coarser scales. Coarse levels make a larger original-image movement appear smaller; refine the estimate as the algorithm returns to finer levels.

Our settings: **21×21 window**, **`maxLevel=3`**, meaning the configured pyramid permits level 0 through level 3, not merely three total levels.

**Explain it to anyone:** “Follow the little patterns from the previous picture to the next. First look at a smaller, simpler view to estimate the movement, then refine it in the detailed picture.”

## 10.5 Forward–backward consistency

Track a point old→new, then new→old. A plausible match should return close to where it started.

Both direction status flags must succeed, and the round-trip position error must be **no more than 1 pixel**. Require at least **8 good points** and at least **60%** of the input feature set passing.

This catches many unreliable correspondences. It does not prove correctness: a repeated texture or consistent wrong match can sometimes pass.

## 10.6 RANSAC and a partial affine/similarity transform

Individual feature tracks can be wrong. We need a motion that agrees with many points, not an average pulled around by outliers.

**RANSAC** means **Random Sample Consensus**. It repeatedly proposes a model from small samples and asks how many observations agree. Agreeing observations are **inliers**; disagreements are **outliers**.

We use `estimateAffinePartial2D`: a constrained 2D transform representing translation, rotation and uniform scale. It is commonly described as a **similarity transform**. It does not model arbitrary shear, unequal axis scaling or general perspective deformation.

Fit settings:

- RANSAC reprojection threshold **2 pixels**.
- At most **300 iterations**.
- Algorithm confidence **0.99**.
- **10 refinement iterations**.

Algorithm confidence concerns the fitting procedure’s sampling criterion, **not a 99% probability that the PCB location is correct**.

An additional guard requires inlier ratio at least **75%** and median fit error at most **1.5 pixels**. The **median** is the middle error, less dominated by one extreme value than the mean.

## 10.7 Motion, appearance and time guards

Accept the update only if:

- Scale is between **0.95 and 1.05** for that step.
- Rotation magnitude is at most **25°** per step.
- Seed-centre shift is at most **80 pixels** per step.
- Transformed crop remains inside source bounds.
- At least **500 blue pixels** and **15% blue fraction** still support the transformed seed.

Time restrictions:

- Positive step interval no greater than **0.25 s**.
- Full-localisation age below **0.5 s** for reuse.

The refresh condition is evaluated when the next sample is processed, not by a hard real-time timer guaranteeing rediscovery exactly every half-second.

If tracking fails a guard, clear the reusable state and run full localisation. If full localisation succeeds but features are insufficient, that frame may still be inspected; future frames cannot rely on an invented tracker state. If localisation fails, emit UNKNOWN and do not run model inference on a fabricated crop.

## Alternatives to this tracker

- **Full localisation every frame:** selected initially; more expensive. No accumulated motion estimate, but still can mislocalise individually.
- **Dense optical flow:** estimates motion over many/all pixels; richer, potentially more work. Not benchmarked as a replacement here.
- **ORB/SIFT descriptor matching:** identifies and matches distinctive features, potentially useful for wider changes/reacquisition. Different compute, matching and ambiguity behaviour; no comparative result here.
- **Kalman prediction:** predicts state from a motion model and measurements. Prediction alone does not create new visual evidence or establish component presence.
- **Full homography:** can model planar perspective changes but has more degrees of freedom and can fit undesirable distortion. Our selected tracker uses a more constrained transform; no claim that homography was benchmarked and rejected.
- **Neural tracker:** another learned inference path with its own data/behaviour/compute needs.
- **Precomputed plate-angle lookup:** depends on repeatable mechanics and camera geometry; our tracker follows observed movement, not a static angular map.

The deployed tracker’s rationale is measured cost reduction plus explicit failure/refresh behaviour. Real glare, occlusion and multi-object stress qualification remains a separate task.

# 11. Extract a straight rectangular view: perspective warp

## What the source quad represents

After localisation or tracking we have four crop corners in the original camera image. They describe the region to extract, not component classification boxes.

We create destination corners at the edges of a rectangular pixel grid. Width and height are rounded from the source quad’s edge lengths, with a minimum of two pixels.

`getPerspectiveTransform` finds a **3×3 homography matrix** mapping the four source corners to the destination corners. A homography represents a projective mapping of a plane between images.

`warpPerspective` uses this mapping to sample the source image into the destination grid. With the helper’s defaults it uses linear interpolation.

### Why use this if tracking uses only a similarity transform?

They are different operations:

- Tracking estimates how the already-selected geometry moved between images.
- Warping maps the resulting four-corner region into the model’s rectangular crop view.

The helper uses a general four-point mapping. In this system the geometry starts as a rotated rectangular fit and is propagated by a constrained transform. Therefore **do not sell it as calibrated recovery of the PCB’s true physical perspective or dimensions**.

## Orientation limitation

The rectangle is made **long-axis horizontal**. A long rectangle has two equivalent horizontal directions: either end can be on the left. This leaves a **180° semantic ambiguity**.

It is not guaranteed that the IC end is always left or the terminal end is always right. Geometry does not know the names of the two ends. Resolving this would need additional semantic/reference evidence.

## Alternatives

- **Axis-aligned crop:** simple and avoids rotation resampling, but includes more background for diagonal boards and leaves strong orientation variation.
- **Rotate the full frame then crop:** another possible implementation; can do unnecessary resampling/work outside the subject.
- **Affine warp:** sufficient for constrained rotation/scale/translation cases; would need a validated replacement and matching coordinate conventions.
- **Calibrated rectification:** correct for camera/lens/known-plane geometry if calibrated. Not currently established by this crop helper.
- **Detect directly in the full frame:** avoids localisation failures but allocates model input to background. Historical full-frame inference exists, but is not a compatible substitute for crop-trained weights without testing.

**Explain it to anyone:** “We cut out the selected board region and place it straight on a new sheet. That makes the view more consistent, but it does not reveal hidden detail or tell us which end is which.”

# 12. Fit the crop into the model without stretching: letterboxing

The network expects **1280×1280**. The native crop is usually a wide rectangle.

## Resize and aspect ratio

For crop width `w` and height `h`, choose:

`scale = min(1280/w, 1280/h)`.

Then round the resized dimensions:

`new_width = round(w × scale)`

`new_height = round(h × scale)`.

This makes the crop fit inside the square while retaining its aspect ratio, apart from unavoidable integer rounding.

Use **bilinear interpolation**, `INTER_LINEAR`. It estimates a new sample from surrounding source samples with weights based on distance. It does not create independently observed fine detail.

## Padding and centring

Add borders to fill the remaining square. The selected border value is **114 in each BGR channel**: a neutral grey.

Padding is centred with deterministic rounding. If the number of remaining pixels is odd, one side can have one more pixel than the other. The code uses `round(remaining/2 − 0.1)` to select the leading border consistently and puts the remainder on the other side.

This **letterboxing** is like putting a wide photograph on a square sheet without distorting it.

### Worked example — illustrative, not a measured crop

Suppose the native crop is **250×100**:

- Scale: `min(1280/250,1280/100) = 5.12`.
- Resized picture: **1280×512**.
- Horizontal border: zero.
- Vertical border: `1280−512 = 768`, or **384 top and 384 bottom**.

The model sees a wide board image across the middle of a square, not a board stretched to become square.

There are two distinct kinds of margin:

1. **16 source pixels around the crop extent:** actual nearby camera content.
2. **Grey letterbox border:** manufactured constant pixels outside the resized crop.

They are not interchangeable.

## Why 114 and 1280?

They are part of the selected training/calibration/serving contract. Consistency is established; a controlled study proving grey 114 or model side 1280 optimal for this product is not recorded.

## Alternatives

- **Stretch to square:** uses all pixels but changes object proportions. Incompatible with the selected prepared-input convention unless retrained/revalidated.
- **Centre crop to square:** avoids borders but can cut off components.
- **Different padding colour, reflection or edge replication:** possible, but changes input distribution; reflection can fabricate repeated visual structure.
- **Nearest-neighbour resize:** no smooth interpolation, often blocky when enlarging.
- **Bicubic/Lanczos:** different smoothness/sharpness and possible ringing, with different computation. Not benchmarked here as model improvements.
- **Area resize:** commonly useful for shrinking; not a universal replacement for the selected enlargement path.
- **Smaller model input:** might reduce work, but changes detail representation and requires model/compiler validation. Not a runtime toggle with guaranteed equivalent predictions.

### A preview that is not the model input

The shared crop helper also constructs a **512×256 letterboxed display preview**. The model path uses the **native crop**, then its own **1280×1280 letterbox**. It does not feed a 512-pixel preview into the model and upscale that again. Confusing those paths would misdescribe both information loss and model geometry.

# 13. Retain the coordinate mapping

Every crop/resize changes coordinates. A model detecting something at `(100,500)` in its square is not referring to `(100,500)` in the original camera frame.

Let:

- `M` map original source coordinates to native crop coordinates.
- `L` map native crop coordinates to padded model coordinates.

The total mapping is **`L × M`**, with the rightmost operation applied first. Retain **`(L × M)⁻¹`** to map back.

An **inverse** reverses a transformation. A **homogeneous coordinate** writes a 2D point as three numbers so translation and projective operations can be represented as matrix multiplication followed, when needed, by division by the third coordinate.

The resize mapping uses the actual rounded width/height ratios, not only an ideal scale. This avoids introducing preventable coordinate error from integer rounding.

After inference, transform **all four corners** of the predicted box. In the source view they may form a rotated quadrilateral.

**Explain it to anyone:** “We keep the instructions for every move and resize, so we can put the answer back exactly where it belongs on the original picture.”

**Alternative:** infer reverse coordinates from approximate crop sizes or assumed margins. Simpler to sketch, but brittle when crop geometry and rounding vary. Stored matrices preserve the actual operations.

# 14. Express colour and intensity in the model’s convention

## BGR → RGB

The training/reference model expects RGB, while OpenCV’s image is BGR. Swap the outer channels.

This is not an enhancement and does not change the intended colour; it changes how values are ordered.

## Float normalisation: divide by 255

**Normalisation** here means mapping 8-bit channel values to the model’s expected scale:

`x = channel_value / 255`.

Thus 0 maps to 0; 255 maps to 1; 128 maps to approximately 0.502.

This is **not** histogram equalisation, local contrast enhancement, statistical mean subtraction or unit-variance standardisation. “Normalisation” is a broad term; the precise formula matters.

Reference values use **float32**, a 32-bit floating-point representation. Floating point approximates real numbers with finite precision. Arithmetic order and rounding can affect the exact result later quantised.

## Why we use exactly this

This is how the selected training/reference inputs are defined. If training sees 0–1 and serving sends 0–255, the model receives a fundamentally different magnitude. Dividing twice is also wrong: white would become about 0.00392 instead of 1.

**Alternatives:** mean/std normalisation, −1 to +1 scaling, keeping raw 0–255 or learned preprocessing. All are valid for models trained/exported with those conventions. They are not valid substitutes merely because they are common elsewhere.

**Explain it to anyone:** “The AI learned a particular measuring scale. We must use the same units when we ask it a question.”

# 15. INT8 quantisation: fit values into the accelerator’s numerical system

## Precision, quantisation and calibration

A **signed 8-bit integer**, INT8, represents integers from **−128 to 127**. Float32 can express many more values and magnitudes but uses four bytes per element rather than one.

**Quantisation** maps a range of real-valued numbers onto a finite set of integer levels. Nearby real values can map to the same integer, so the mapping generally loses numerical detail.

**Calibration** estimates useful numerical ranges from representative images during compilation. The selected compilation used **90 real preprocessed base training views**. Calibration is neither live image normalisation nor retraining the model.

## Our compiler’s convention

For normalised value `x`:

`q = clip(round(x × scale + zero_point), −128, 127)`.

For corresponding dequantisation:

`x_approx = (q − zero_point) / scale`.

- **Scale:** determines how real values map onto integer spacing.
- **Zero point:** shifts the representation so the numerical origin need not coincide with integer zero.
- **Round:** choose a representable integer according to the reference rounding rule.
- **Clip/saturate:** limit values that exceed the allowed range.

Some libraries instead define scale as the reciprocal of this convention, giving formulas with division in quantisation. Never copy a familiar formula without matching the actual MPK definition.

### Illustrative arithmetic only

If `scale=100`, `zero_point=−50` and `x=0.5`, the unrounded integer is 0. If `x=0.504`, the unrounded integer is 0.4 and may round to 0. Different real values have collapsed to the same integer.

These numbers explain the idea; they are not asserted to be our model’s input calibration parameters.

## Why not just use floating point on the board?

The selected compiled artefact and MLA input contract are INT8. Switching to float32 is not just choosing a different array type; it changes the compiled execution contract.

Whether a different supported precision would offer acceptable speed/accuracy needs a separate compilation and measurement. We do not claim every Modalix path must always use INT8.

## Quantisation is not “free accuracy”

The compiled replay had real score/localisation differences from FP32, including a missing-terminal result falling below the selected threshold. Exact input preparation prevents avoidable implementation errors; it does not erase approximation inside the quantised network.

**Explain it to anyone:** “We express measurements using a shorter ruler with fewer marks because that is what this compiled hardware programme expects. We must check whether rounding away the smaller differences changes the answer.”

# 16. Lookup tables: do the exact same arithmetic without repeating it

An input channel byte has only **256 possible values**. For a fixed numerical contract, its final quantised value is always the same.

A **lookup table**, or **LUT**, precomputes the answer for each possible input byte. Instead of dividing, scaling, rounding and clipping every image element, the packer indexes the table.

The reference table construction reproduces the accepted path’s numerical details: float32 `/255`, the SDK’s subsequent scaling/rounding convention, signed clipping and output representation. It is not merely a visually similar approximation.

The selected input contract has one shared quantisation-parameter pair, allowing the same 256-entry conversion table across channels. Another compiler contract could require different handling; the implementation rejects unsupported layouts/parameters.

**Analogy:** “If a shop has only 256 possible prices to convert into another currency, calculate the correct conversion once for each price, then use the list.”

## Why not just use NumPy indexing?

We did initially. The profiling sequence moved from exact NumPy LUT transforms to OpenCV LUT kernels and achieved a substantial throughput improvement. General array expressions can incur indexing overhead and full-image temporary allocations.

Then native fusion removed the need for separate full RGB and quantised intermediate images.

**Alternative:** an arithmetic vector kernel could also implement quantisation, but reproducing every rounding detail and beating the selected path must be demonstrated. A LUT is especially natural for a finite 8-bit input domain.

**Important boundary:** the combined conversion is exact relative to the selected reference. That does not make the underlying INT8 quantisation lossless relative to real-valued model arithmetic.

# 17. Tessellation and tile packing: put correct numbers at correct addresses

## Logical content versus physical layout

Two documents can contain exactly the same words but arrange them into different columns. Reading column-major material as ordinary lines scrambles the message.

The same problem occurs with tensors. The **logical tensor** describes coordinates and values. The **physical layout** describes where those values sit in memory.

Our logical model input is **`[1,1280,1280,3]`** with channel-last semantics. The compiler expects input tiles **`[1280,64,3]`**: full-height, 64-pixel-wide strips with three channels.

There are **20 strips** across the 1280-pixel width. Packed bytes traverse each strip in the required order rather than simply reading the full image row by row.

- One strip: `1280×64×3 = 245,760` bytes.
- Twenty strips: **4,915,200 bytes** total.

No extra input padding bytes are required by this selected contract. Output packing has its own different blocking/padding rules; do not transfer input assumptions to output.

**Tessellation** means arranging data into tiles. **Detessellation/untiling** reverses the physical arrangement. **HWC** means height, width, channel order; it does not by itself specify the complete tiled memory traversal.

## Why it matters so much

A tensor can have the right byte count and every correct quantised value yet still produce nonsense if the accelerator interprets them at the wrong coordinates.

Historical pipeline investigation confirmed real input/output layout faults. This is not only a theoretical concern. Current preparation reads the compiler contract rather than assuming a template layout.

## Alternatives

- **Flat row-major RGB:** correct only if the compiler expects it, which this compiled model does not.
- **SDK general transforms:** correctness reference; initially expensive in this pipeline.
- **Our explicit packing:** faster for the supported fixed contract; refuses layouts it does not know.
- **A different compiled layout:** would require compiler-supported changes and end-to-end validation, not merely changing a JSON label.

**Explain it to anyone:** “We have the right numbers, but the chip also expects them on the right shelves. Putting them on the wrong shelves changes which pixels the chip thinks it sees.”

# 18. Native fusion and OpenMP: reduce trips through memory

## Fusion

Without fusion, the pipeline might create:

1. A reordered RGB image.
2. A floating-point image.
3. A quantised image.
4. A physically tiled buffer.

Each full image requires reading/writing millions of elements. **Memory bandwidth** is how quickly data can be moved; allocation and scheduling add other costs. Faster arithmetic alone may not help enough if repeated movement dominates.

Our native kernel reads BGR bytes, selects channels in RGB order, applies the exact LUT and writes directly to the correct tiled output locations. It does not resize, interpolate or change crop policy.

**Fusion** means combining operations into a pass without unnecessary full-size intermediate arrays. It does not mean all preprocessing, decoding and inference became one kernel.

## Native code, ABI and Python

The library is C++ with a **C ABI**, a defined function-call boundary usable from Python through **ctypes**. **ABI** means Application Binary Interface: agreement about names, arguments and calling conventions at compiled-code level.

The call releases Python’s **GIL**, the Global Interpreter Lock, so native work is not forced to run under that Python execution lock. This does not itself parallelise code; OpenMP supplies this kernel’s parallel workers.

## OpenMP and eight workers

**OpenMP** is a shared-memory parallel programming system. Independent parts of the image are processed by multiple workers, with disjoint destination positions. The call joins the work before returning the finished input buffer.

The selected kernel uses **eight workers**. “C++8” is shorthand for this configuration, not the name of a C++ language version and not proof of the board’s CPU-core count.

Measured warmed camera-free input preparation:

| Implementation | Mean time |
|---|---:|
| Existing OpenCV/NumPy | 8.70 ms |
| Scalar C++ | 18.46 ms |
| Explicit AArch64 NEON | 29.29 ms |
| OpenMP, 2 workers | 9.54 ms |
| OpenMP, 4 workers | 5.15 ms |
| **OpenMP, 8 workers** | **3.24 ms** |
| OpenMP, 16 workers | 3.09 ms |

**NEON** is ARM SIMD: Single Instruction, Multiple Data, meaning one instruction can operate on several data elements. A vectorised implementation can still lose because of table lookup, data arrangement, threading or memory costs. Here the tested explicit NEON implementation was slower; this does not prove NEON is inherently unsuitable.

Eight workers were chosen because sixteen saved only **0.15 ms** in that microbenchmark while occupying more workers. This limits this kernel’s workers, not all threads in the complete pipeline. Existing OpenCV operations also used a thread pool.

Live input-stage comparison: **8.92 → 3.81 ms**. It is not the complete preprocessing time or physical display latency.

**Explain it to anyone:** “Instead of copying the picture through several workstations, workers each take a section, do all the required conversions, and put it directly in its final place.”

# 19. Correctness checks: how we know an optimisation did not silently change the input

## Byte parity

**Parity** here means agreement with a reference implementation. **Byte-exact** means every byte matches, not that two display images look similar.

The startup/checking chain covers:

- Supported shape, type and contiguous storage.
- MPK layout and quantisation assumptions.
- Native ABI and requested kernel availability.
- Library identity through SHA-256.
- All 256 input levels and random-pattern comparisons.
- Native output against the accepted fast preparation, whose own preflight compares with SDK preparation.

Recorded camera-free native tests also compared **all 4,915,200 packed bytes** for **31 prepared reviewed images**, across tested implementations. Guard regions around output buffers were checked for unintended writes.

The feature-ROI optimisation separately checked ordered feature points against full-frame detection. Crop optimisation compared selected crop records, including UNKNOWN outcomes. Different changes require different notions of equivalence.

## Hash versus correctness

A **SHA-256 hash** is a content fingerprint. It can establish that the library is the approved byte sequence. It cannot, by itself, establish that those bytes implement a good algorithm. That comes from reference comparisons, tests and application evidence.

Unsupported contracts fail before camera start rather than silently guessing.

## What the checks do not prove

- That the PCB was the right subject under every possible lighting condition.
- That the crop preserves every possible component configuration.
- That tracking is reliable under all glare/occlusion conditions.
- That the model is accurate on new independent parts.
- That INT8 inference equals FP32.
- That the system is qualified for continuous industrial operation.

Also, pose reuse changes the selected crop relative to rerunning the full selector every time. Exact packing of that crop does not mean tracking and full-localisation inputs are pixel-identical.

# 20. What we deliberately do not add to the selected preprocessing

## CLAHE

**Contrast Limited Adaptive Histogram Equalisation** adjusts local contrast using neighbourhood intensity distributions while limiting amplification. It can expose dim detail, but can also amplify noise and change the model’s learned appearance distribution.

Not part of this pipeline. The record does not show a controlled experiment establishing it as worse; do not say “we tried CLAHE and it failed.”

## Sharpening

Typically emphasises intensity differences, often by adding a high-frequency component. It may make edges look crisper but can amplify noise and produce halos. It cannot restore information lost to severe blur or inadequate optical resolution.

Not selected; no measured head-to-head rejection recorded.

## Adaptive exposure/colour correction

Per-frame appearance changes can make inputs more consistent or can destabilise colour thresholds and model appearance. The selected software does not add a custom adaptive illumination enhancement step. Camera-side automatic settings must not be assumed from absence of such software.

## Background replacement by a segmentation mask

The blue mask finds geometry; it does not erase the components or replace the background inside the final colour crop.

## Camera calibration and lens undistortion

**Lens distortion correction** uses calibrated lens parameters to undo systematic image bending. It is distinct from rotating/warping a selected rectangle. No calibrated undistortion stage is established in this selected preprocessing.

## Super-resolution

A learned enlargement model can generate plausible high-frequency detail but is another inference system and can invent visually convincing structure. Ordinary bilinear resizing is used here; we do not claim to reconstruct the true missing fine detail.

## Favourable-region gating

We do not only inspect an easy portion of the plate’s rotation. The tracker feature ROI is a compute restriction around a currently located board, not an allowed-angle gate.

## Temporal verdict reuse

We do not use “it was present in the previous frame” as this frame’s model evidence. Geometry reuse and verdict reuse are different design choices.

# 21. Training, calibration and serving must agree

**Training** adjusts model weights. **Calibration** establishes compiled numerical ranges. **Serving** prepares real inputs and executes the model. These stages can be implemented by different software, so consistency must be deliberate.

They must agree on:

- What area is cropped and which target extent is retained.
- Orientation policy, including possible 180° reversal.
- Resize and interpolation.
- Border value and placement.
- RGB versus BGR.
- `/255` exactly once.
- Compiler numerical and physical layout contracts at the serving boundary.

Training augmentation is allowed to vary selected properties to teach tolerance. Validation and calibration should use the deterministic serving-compatible preparation rather than random augmented views.

**Measured warning from our history:** applying the new crops to the old detector did not automatically improve it. On one 42-image comparison, the crop inputs lost IC detections. We then prepared/reviewed crop-compatible training examples and trained the selected candidate. A cleaner-looking crop is not proof of a better detector.

**Explain it to anyone:** “If we teach someone to recognise objects in one kind of photograph, we cannot silently switch to a different kind on exam day.”

# 22. One complete example to retell

This is a conceptual walkthrough, not a fabricated measurement from a recorded frame.

1. A recent decoded image shows the blue PCB diagonally on the plate.
2. HSV selection highlights likely blue substrate pixels.
3. Closing joins separated patches around the components.
4. Outer contours, a hull and rotated rectangles produce plausible seeds.
5. The strongest seed passes size/colour tests without an equally plausible competitor.
6. Grayscale/blur/Canny provide intensity-boundary points.
7. Only edges near the seed influence extent; seed corners remain included.
8. The fitted extent is expanded by 16 source pixels and checked against camera bounds.
9. Corners within the substrate seed initialise tracking for later frames.
10. Original colour pixels are warped into a long-axis-horizontal native crop.
11. That crop is bilinearly resized without stretching and centred on a 1280-square grey canvas.
12. A combined native pass writes RGB-meaning, normalised/quantised values straight into compiler tile order.
13. The MLA receives exactly the required 4,915,200-byte input buffer.
14. On a later sample, reliable LK/RANSAC geometry can replace steps 2–8, within the refresh/time limits. The remaining preparation and a fresh model execution still occur.
15. The retained inverse matrix later maps model findings back to the source image.

At no point did the colour mask or Canny decide whether the IC was missing. Their job was to prepare the question correctly.

# 23. A compact teaching vocabulary

| Term | Explanation you can say aloud |
|---|---|
| Pixel | One sampled location in a picture |
| Channel | One numerical component of its colour |
| Mask | A map saying which picture locations are selected |
| HSV | A way to describe colour family, colourfulness and brightness |
| Morphological closing | Bridge small gaps in a selection before measuring its overall shape |
| Contour | A traced boundary |
| Convex hull | The rubber-band envelope around a shape |
| Minimum-area rectangle | The smallest enclosing rectangle, allowed to rotate |
| Gaussian blur | Weighted local averaging to reduce rapid noisy variation |
| Gradient | How quickly brightness changes and in which direction |
| Canny | A method for finding and linking sharp intensity changes |
| Hysteresis | Let strong evidence support connected weaker evidence |
| ROI | The part of the picture where a computation is needed |
| Halo | Extra surrounding pixels needed to preserve neighbourhood behaviour |
| Feature/corner | A small distinctive pattern that can be located again |
| Optical flow | Estimated movement of image patterns |
| Pyramid | Coarse-to-fine versions of the image for handling movement |
| RANSAC | Find the movement supported by many points while resisting bad matches |
| Inlier | A point agreeing with the fitted movement |
| Similarity transform | Translation, rotation and one uniform scale |
| Homography | A projective mapping between planar image coordinates |
| Warp | Resample pixels into new coordinates |
| Interpolation | Estimate a value between existing samples |
| Letterbox | Fit without stretching and fill the unused border |
| Normalisation | Express values on the model’s expected numerical scale |
| Quantisation | Map values onto a finite set of numerical levels |
| Calibration | Use representative data to set compiled numerical ranges |
| LUT | A precomputed answer for each possible input value |
| Tensor | A numerical array with defined dimensions |
| Tessellation | Arrange tensor values in hardware-required tiles |
| Fusion | Combine operations to avoid unnecessary intermediate data |
| SIMD | One instruction operating on multiple data values |
| OpenMP | A mechanism for parallel native workers |
| Byte parity | Every output byte agrees with the reference |
| UNKNOWN | Insufficient trustworthy evidence, not a pass or a missing-component finding |

# 24. The five most important messages

1. **Preprocessing is a contract, not cosmetic cleanup.** Geometry, colour, numbers and memory layout all matter.
2. **Different cues solve different problems.** Colour identifies likely substrate; edges add extent; tracking estimates motion; the neural model recognises component states.
3. **Optimisations must preserve the right thing.** Some preserve exact bytes; others deliberately change geometry and need separate application checks.
4. **Our strongest alternative comparisons are measured.** Canny-only versus hybrid, full-frame versus ROI features, and native packing kernels have evidence. Untested alternatives do not have invented rejection stories.
5. **A correct input is necessary, not sufficient.** It does not guarantee a correct prediction, independent accuracy or qualified deployment.

## Source map and further reading

Implementation authority is the frozen selected runtime and helpers; historical source headers describing “offline” experiments do not mean those helpers are absent from production.

- `deployment/portable-v1/runtime/launcher/latest_frame_stream.py`: stage order and input handoff.
- `deployment/portable-v1/runtime/launcher/fast_crop_inference.py`: selected localisation, LUT semantics and contract guards.
- `deployment/portable-v1/runtime/launcher/pcb_pose_tracker.py`: exact corner/LK/RANSAC/time policies.
- `deployment/portable-v1/tools/analysis/portable_hybrid_crop.py`: mask, seed tests and local edge extent.
- `deployment/portable-v1/tools/analysis/portable_canny_crop.py`: rectangle ordering and native crop warp.
- `runtime/launcher/crop_geometry.py`: letterbox and coordinate mapping.
- `runtime/launcher/native/fused_input.cpp`: fused channel/LUT/tile addressing and worker variants.
- [Hybrid crop experiment](../operations/hybrid-crop-experiment-20261115.md): controlled crop-method comparison and limits.
- [Profiling report](../operations/latest-frame-performance-20261116.md): transform optimisations and stage timings.
- [Coordinate/pose report](../operations/coordinate-browser-pose-20261116.md): geometry reuse and publication design.
- [Native packing experiment](../operations/cpp-input-fusion-20261116.md): rejected scalar/NEON variants and selected worker count.
- [Feature ROI report](../operations/tracker-feature-roi-20261116.md): halo, parity and performance.
- [Production selection](../operations/production-pipeline-20261116.md) and [current status](../operations/status.md): release authority and qualification boundaries.
- [Technical presenter notes](summit-presenter-technical.md) and [non-technical presenter notes](summit-presenter-nontechnical.md).
