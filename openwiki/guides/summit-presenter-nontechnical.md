# Tech summit presenter notes — non-technical

Audience: general visitors, salespeople and manufacturing teams. These are speaking notes, not a script to recite. Based on the selected portable production pipeline, not the older full-frame demonstration.

## The 30-second explanation

“We have a camera looking at a circuit board moving on a rotating plate. The system finds the board, prepares a clear view of it, and checks whether an IC and a screw terminal are present or missing. A small SiMa Modalix computer next to the camera does the inspection. The laptop shows the results. The interesting engineering is not just teaching AI what to recognise: it is getting the right image into it quickly, repeatedly, and showing each result on the image it actually inspected.”

## The central idea

An automated visual inspection needs to answer four separate questions:

1. **Where is the thing I want to inspect?**
2. **Can I get a consistent, useful view of it?**
3. **What does that view tell me?**
4. **Can I present that answer without confusing old evidence with the current scene?**

Our system combines ordinary image-processing rules with a learned visual model. Not every step needs AI. Rules help find and frame the board; the learned model recognises the component states.

# Part 1 — How we built it

## 1. Define the question before collecting pictures

Our question is deliberately specific: is the IC present, and is the screw terminal present?

We are not testing whether the circuit works, whether a solder joint conducts, or whether a component has an internal fault. A camera can only support conclusions for which the necessary visual evidence exists.

**Say:** “We start with a measurable inspection requirement, not with ‘let us add AI’.”

## 2. Collect examples from the real view

We collect pictures showing the board at different positions and rotations, with the relevant components present or missing. The moving plate gives changing views of the same inspection subject.

The actual camera arrangement matters. If a component looks tiny during training but much larger in operation, the model is being asked a different visual question. Lighting, distance, focus and motion all influence what information is available.

Adjacent video frames are also not independent examples: hundreds of near-identical pictures do not replace different physical parts and capture sessions.

## 3. Mark the evidence and review it

A person marks the component or the place where the missing component should be. We teach four visual categories: IC present, IC missing, terminal present and terminal missing.

This distinction is important: **not seeing a confident “present” result is not, by itself, proof that a component is missing.** A blurred or badly framed picture could also explain it. We explicitly provide examples of the empty component locations.

## 4. Prepare the same kind of image the live system will use

We find and crop the board, straighten that view, and fit it into the model’s required image size without stretching its proportions.

Training examples include controlled variations such as brightness changes, rotation and mild blur. These help the model encounter some variation before deployment. They do not create genuinely new physical specimens.

**Say:** “The training image and the live inspection image must tell the same visual story.”

## 5. Teach the model, then prepare it for the board

Training adjusts the model so that its predictions better match the reviewed examples. This work happens before the demonstration; the station is not continually retraining itself while visitors watch.

We then convert the trained model into a form the Modalix accelerator can execute. That includes a more compact numerical representation and a hardware-specific memory arrangement. We check the exported model and test the compiled model rather than assuming conversion preserves everything perfectly.

## 6. Package a repeatable system

We package the model, runtime code, settings and dependencies together and verify their identities before running. This helps prevent “the same demo” from silently becoming a different combination of files.

Training quality, image preparation, hardware execution and the display all need checking. A fast video stream alone does not prove accurate inspection.

# Part 2 — What happens live, stage by stage

## 1. The camera captures the moving scene

The fixed camera sees the circuit board travelling around the rotating plate. It sends a compressed video stream over the local network.

The board computer reconstructs the pictures from that stream. The inspection is local: it does not need to send each picture to a cloud AI service.

## 2. We separate watching from inspecting

There are two jobs: keeping the video view moving and doing a more expensive inspection.

We keep those jobs separate. If inspection takes longer than the interval between camera pictures, we take a recent picture for the next inspection instead of building an ever-growing queue of old pictures.

**Analogy:** A person checking a moving conveyor should look at what is there now, not work through a pile of old photographs while the conveyor moves on.

This is a deliberate freshness trade-off: we do not claim to inspect every camera frame.

## 3. We find the board using colour and shape

The board has a recognisable blue surface. We first look for groups of pixels with that colour, then ask whether their size and shape are plausible for our board.

Colour alone is not enough: another blue object could be present. We also look for changes in brightness that indicate nearby edges. Those edges refine the area we need to include.

The colour gives us a likely starting point; local edges help establish the useful crop. We leave a margin so that nearby components are not cut off.

If there is no plausible board, several equally plausible boards, or the crop would extend outside the camera image, we report that the view cannot be established reliably. We do not invent a successful inspection.

## 4. We reuse its recent position without reusing its answer

The board moves continuously, so we do not need to rediscover its full outline from scratch for every inspection.

We follow small visual features on the board to estimate how it has moved. We check that this movement is believable and regularly find the board again from the full image. If tracking becomes unreliable, we return to finding it afresh.

**Important sentence:** “We reuse the board’s position, not the previous inspection result. The AI still checks each accepted inspection image.”

One optimisation is to search for these tracking features only near the board we have already found, rather than spending that effort over the whole camera image. This is not a restriction to one convenient part of the plate’s rotation.

## 5. We make a consistent inspection view

We extract the board’s rotated rectangular region and map it into a straight rectangular picture. We resize it while keeping its proportions and add neutral borders to make the square image required by the model.

That makes the relevant area occupy more of the model’s view instead of asking the model to spend most of its input on the plate and background.

Enlarging does not manufacture fine detail that the camera never captured. It changes how the available information is presented to the model.

We do not add a cosmetic sharpening or contrast-enhancement stage to this selected pipeline.

## 6. We arrange the picture for the accelerator

The accelerator expects colours and numbers in a particular order. We convert the prepared picture into exactly that representation.

We made this preparation faster by combining several memory-processing steps into a native implementation and doing that work in parallel. We check that its output matches the reference preparation exactly.

**Say:** “A faster AI chip is not enough if the surrounding software spends too long preparing every picture.”

## 7. The model looks for present and missing states

The model produces possible findings, their positions and confidence scores. We remove overlapping duplicate findings and map the remaining positions back onto the original camera image.

A confidence score is the model’s score for a prediction, not a guaranteed probability that the overall inspection is correct.

## 8. We show the answer on the right picture

The board sends compact result data to the laptop rather than drawing and saving an annotated image for every inspection.

The laptop matches each result to the exact picture inspected and draws the findings there. The independent live view can continue moving, but an old finding is not painted onto a newer, different view.

The dashboard can show **Present, Missing, Unknown or Conflicting**. If both present and missing evidence appear for a component, it reports a conflict rather than quietly choosing the more reassuring answer. Missing or stale evidence is not a pass.

## 9. We retain evidence and monitor the run

The system records detections, stage timings and run information. Those records help us investigate whether a problem came from the image, board location, model, transmission or display.

This demonstration reports findings; it is not currently operating an automatic reject mechanism or establishing an electrical pass/fail decision.

# Part 3 — What our optimisation achieved

The production path combines:

- A recent-image inspection policy instead of accumulating stale frames.
- Position tracking with regular rediscovery of the board.
- Less wasted tracking-feature computation outside the board area.
- Faster, checked image-to-accelerator preparation.
- Compact result transmission and drawing on the laptop.

**Safe performance wording:** “In bounded live tests, the camera video decoded at about 30 frames per second while the system performed approximately 15–16 actual model inspections per second.”

These are different measurements. They are not 30 inspections per second, a parts-per-minute rating, or proof of all-day reliability. We have not established a general production accuracy percentage across independent new parts and environments.

## The improvement story: about ten times more inspections

**Speaking version:** “The first working version could inspect roughly one and a half pictures a second. Rather than assuming we needed a faster AI chip, we measured where the time was going. The AI calculation itself took only about four milliseconds. Preparing its input, interpreting its output and producing pictures for the display took much longer. By improving those steps one at a time, we reached roughly fifteen to sixteen actual inspections a second—about a tenfold increase.”

| Milestone | Approximate rate | Plain-language explanation |
|---|---:|---|
| First working crop-aware inspection | **1.5/s** | Prove the full inspection path works |
| Faster picture preparation and result interpretation | **8/s** | Stop repeatedly converting large amounts of data and doing work on predictions that will be discarded |
| Send findings rather than board-generated annotated pictures | **9/s** | Move display-image work to the laptop |
| Reuse the board's checked position | **12–13/s** | Follow movement between full searches; still run a new model inspection |
| Combine and parallelise accelerator input preparation | **13/s** | Do several memory-processing jobs together |
| Find tracking features only near the board | **15–16/s** | Same tracking checks, less irrelevant image area searched |

The intermediate figures are rounded development milestones; some counted attempts where the board could not be located. The final **15.95/s** trial counted **974 actual model inspections**, not just display updates. These were different bounded live runs, not a controlled comparison of the exact same pictures.

**What not to say:** “We reduced camera-to-screen latency from 600 milliseconds to 60 milliseconds.” We have not measured that physical delay. The rate improved by roughly ten times; that is a throughput result. The four-millisecond AI calculation is also not the time for the entire inspection and display.

**Useful takeaway:** “The improvement came from engineering the whole system around the AI, not just making the AI calculation faster.”

# Part 4 — Industry conversations

These are established machine-vision application categories and **possible customer projects**, not features already implemented by this demo. Each needs its own imaging, data, integration and acceptance work.

| Industry | Common application to discuss | First question for the visitor |
|---|---|---|
| Electronics | Component presence/orientation, connector seating, assembly completeness, visible solder inspection | “What must be visible to distinguish a good assembly from a bad one?” |
| Automotive and industrial assembly | Missing clips/fasteners, seal or bead continuity, assembly sequence verification | “At which station can we see the feature before it is covered?” |
| Packaging and consumer goods | Label presence/position, cap presence, pack count, print/date-code checks | “What changes between product variants, and how fast does the line run?” |
| Pharmaceuticals and medical devices | Visible pack completeness, label/code verification, blister occupancy | “What traceability, validation and regulated-process requirements apply?” |
| Food and beverage | Visible grading, surface defects, fill-level or seal checks where observable | “Which faults are visible with ordinary cameras, and which need another sensor?” |
| Metals, plastics and textiles | Visible scratches, dents, moulding defects, fabric defects, dimensional checks | “What is the smallest defect, and how reflective or variable is the material?” |
| Warehousing and logistics | Barcode/text reading, parcel counting, routing, visible package damage | “Do we need identity, counting, damage detection, or all three?” |
| Agriculture and recycling | Produce grading, object classification, material sorting with suitable sensing | “Can appearance distinguish the categories, or is spectral sensing needed?” |

**Suggested transition:** “The reusable idea is capture → isolate the relevant area → inspect → return evidence. For your product, we would choose the camera, lighting, model and decision rules around your actual defect and production speed.”

For customers interested in integration, discuss reject actuators, PLCs, line stops, records and manufacturing-system connections as **project scope**, not existing demo features.

Avoid implying that an ordinary colour camera can prove hidden integrity, chemical composition, sterility, torque or electrical continuity. Some problems need depth, thermal, X-ray, spectral or non-visual measurements.

# Quick answers to likely questions

**“Does this replace an inspector?”**
It automates a defined visual check. What happens to uncertain results and how it fits into human inspection are application decisions.

**“Can it work on our product?”**
“We can assess it. Show us representative good and bad parts, the smallest defect, your line speed and what action should follow a finding.”

**“Does it need the internet?”**
The demonstrated inference runs locally on the Modalix board. The camera, board and display communicate over the local network.

**“How accurate is it?”**
“We have development and replay results, but I would not turn those into a general production accuracy promise. We would qualify your application on representative independent parts and agree false-accept and false-reject limits.”

**“What is distinctive about your implementation?”**
“The whole image-to-result path: board-specific cropping, checked tracking, hardware-compatible image preparation, and exact image/result matching—not simply putting a model behind a camera.”

## Technical/source companion

- [Technical presenter notes](summit-presenter-technical.md)
- [Selected production release](../operations/production-pipeline-20261116.md)
- [Runtime architecture](../architecture/runtime.md)
- [Current state and evidence](../operations/status.md)
