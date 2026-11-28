# The rest of the system, from first principles

## Purpose and scope

This is the companion to [Preprocessing, from first principles](summit-preprocessing-deep-dive.md). Together they explain the terminology in the [technical presenter notes](summit-presenter-technical.md).

The preprocessing guide covers finding the PCB, following its movement, making the model image, and arranging its numbers for the accelerator. This guide covers **everything around that preparation**: what the machine is, how the model learns, how it becomes a board-executable programme, what inference returns, how we turn those numbers into findings, how video/results reach the screen, and what the evidence actually proves.

It also explains the terms used when discussing other industrial applications. Those are possible projects, not implemented capabilities of this demonstration.

### Rules for interpreting the explanations

- **Our implementation:** established by selected runtime code, frozen model provenance or recorded trials.
- **Measured choice:** an alternative was actually compared in the recorded work.
- **General alternative:** a legitimate engineering option, not necessarily tested here.
- **Unrecorded rationale:** we know what was selected but not why every exact setting was chosen. We do not invent that decision history.

An analogy helps explain an idea; it is not a literal description of how a computer thinks.

# 1. Start with the physical inspection

## PCB, IC, screw terminal, footprint and solder

A **PCB**, or **printed circuit board**, mechanically supports components and connects them through conductive patterns. The blue surface is an appearance cue we use to find this particular board; blue is not what makes something a PCB.

An **IC**, or **integrated circuit**, contains electronic circuitry in a small manufactured device, commonly mounted in a package with pins or contact pads.

A **screw terminal** is a connector in which a screw-operated mechanism secures an electrical wire. In this demo, we inspect whether the terminal component itself is present, not whether a particular screw is correctly torqued or a wire is electrically connected.

A **footprint** is the board location and contact pattern intended for a component. An empty footprint can provide evidence that the intended component is missing. That is different from detecting an invisible object: we detect the visible appearance of the empty site.

**Solder** is the material used to form electrical/mechanical joints. A visible component can still have a bad solder joint; a visually acceptable joint can still have an electrical fault.

**Scope:** our four classes distinguish present/missing IC and present/missing terminal. They do not establish solder quality, internal component health or electrical function.

**Explain it to anyone:** “We check whether two expected parts are visibly there. We are not powering the board and proving that its circuit works.”

## Detection, classification, localisation and inspection

- **Classification:** assign a category to an observation, such as IC present.
- **Localisation:** determine where something is. In our preprocessing this means locating the PCB; in detector output it means locating a component-state box.
- **Object detection:** predict categories and their image locations together.
- **Inspection:** the larger activity of acquiring evidence and evaluating an agreed requirement. A detector is one part of that activity.
- **Verdict:** a decision such as accept/reject under a defined policy. A detection is evidence, not automatically a final industrial verdict.

**Machine vision** means using imaging and computation to extract useful measurements or decisions from a physical scene. **Computer vision**, often **CV**, is the broader field of extracting information from images. **Classical CV** here means designed image-processing/geometric algorithms rather than a learned neural detector.

# 2. What the board, host and accelerator actually are

## Computer board versus circuit board under inspection

The word **board** has two meanings here:

1. The PCB being inspected.
2. The SiMa Modalix computing board doing the inspection.

A **computing board** is a physical assembly containing processing hardware, memory, network interfaces and supporting electronics. **SiMa Modalix** identifies the selected edge-computing platform; it does not, by itself, establish our exact silicon SKU, core count, memory size or power consumption.

A **SKU** is a specific product variant identifier. Different variants in a product family may have different capabilities. We should not quote hardware details that the package evidence does not establish.

## CPU, GPU and MLA

A **CPU**, Central Processing Unit, is a general-purpose processor. It runs operating-system tasks and ordinary programme instructions. Here CPU-side work includes orchestration, OpenCV geometry, tracking and output interpretation.

A **GPU**, Graphics Processing Unit, is a processor designed for large amounts of parallel arithmetic. GPUs are commonly used for neural-network training; the selected training script requires a CUDA-capable GPU. **CUDA** is NVIDIA's computing platform for using supported GPUs. This does not mean the deployed Modalix inference is running on that training GPU.

An **accelerator** is hardware specialised to make a category of computation more efficient. The **MLA**, Machine Learning Accelerator, executes the compiled neural network on the Modalix platform. **Gen2** identifies the compiler target's accelerator generation, not an independently verified specification of every board subsystem.

**Analogy:** the CPU is the general workshop coordinator; the MLA is a specialised machine for one large class of numerical jobs. The coordinator still has to prepare material and handle the result.

### TOPS

**TOPS** means trillions of operations per second, a hardware arithmetic-rate specification under particular assumptions. It is not frames per second, model accuracy, or camera-to-display latency. The meaning depends on numerical precision, which operations are counted and how effectively a workload uses the hardware.

We do not have a verified selected-hardware TOPS claim in this writeup. Even a verified rating would not replace an end-to-end benchmark.

## Edge, local, host, offline and runtime

- **Edge inference:** run the model near the camera/process rather than send each image to a remote cloud service.
- **Local network:** the nearby network connecting camera, board and laptop; local does not automatically mean isolated or secure.
- **Host:** the laptop/workstation controlling the run and displaying results. It is not the board's neural accelerator.
- **Offline development:** training/export/compilation work performed outside the live inspection loop. “Offline” can also mean installing from already-downloaded files; it does not always mean the computer has no network connection.
- **Runtime:** software and activity involved in executing the deployed system.
- **Serving:** executing a prepared model on incoming inputs. It is not the same as serving a web page, although both happen in the overall system.

Our host decodes video and renders findings; model execution stays on the SiMa board. A laptop showing the answer does not imply its CPU/GPU performed the neural inference.

## Alternatives and what we can actually say

A powerful host GPU, another edge accelerator or cloud inference are possible alternatives. Their trade-offs include integration, hardware cost, power, network dependence and processing capability. The record establishes our Modalix implementation, not a comparative proof that it beats every alternative.

# 3. Software layers: programmes, libraries and packages

## Language versus library

A **programming language** expresses instructions. A **library** is reusable code called by a programme. A **package** bundles code or supporting resources for installation/use.

- **Python:** the language used for much of the orchestration.
- **NumPy:** a Python library for numerical arrays and operations on them.
- **OpenCV:** a computer-vision library, much of whose heavy work is implemented in compiled native code.
- **C++:** the language used for our native fused input kernel.
- **OpenMP:** the system used to create parallel workers inside that native kernel.

**Orchestration** means coordinating stages—getting inputs, calling routines, checking state and passing results along. It does not mean all heavy arithmetic runs as individual Python instructions.

**Native code** is code compiled for the target machine/platform rather than executed as ordinary high-level Python operations. Native code is not automatically faster; our tested scalar C++ and explicit NEON implementations lost to the existing preparation path.

A **kernel** can mean a small computational routine, such as our packing kernel. In image filtering, the same word means a neighbourhood of weights. Neither meaning here means the operating-system kernel.

## APIs, parsers, configuration and SDKs

An **API**, Application Programming Interface, defines how software components call each other: function names, inputs, outputs and expected behaviour.

A **parser** reads structured information and turns it into a usable internal representation. Parsing a package description is not executing the network or proving the description is correct.

A **configuration** supplies selected values that control an implementation. A wrong configuration can produce wrong behaviour even when programme code is unchanged.

An **SDK**, Software Development Kit, supplies tools/libraries/interfaces for a platform.

Our named SiMa pieces:

| Name | What it does in plain language |
|---|---|
| `sima.operations.SimaModelRunner` | The API object through which we configure and execute the compiled neural network |
| `mpk_parser.Parser` | Reads the compiler's model-package description |
| `ev_transforms.transforms` | Reference routines translating between ordinary tensors and compiled input/output representations |
| ModelSDK 2.0.0 | The recorded toolchain used to compile/calibrate the selected model |
| `simaaidecoder` | A GStreamer element using the SiMa video decoder |
| `libportable_input.so` | Our shared library for native fused input preparation |
| `libgomp.so.1` | The OpenMP runtime library required by that native implementation |

In `sima.operations.SimaModelRunner`, dots describe a code namespace path: package, module and named class. They are not extra processing stages.

## Shared libraries, ABI and prerequisites

A **shared library**, often a Linux `.so` file, contains compiled functions loaded by programmes at runtime. The `.so` suffix means shared object.

An **ABI**, Application Binary Interface, is the compiled-level calling agreement: arguments, function boundaries and representation conventions. A library with an incompatible ABI can fail even when its name looks correct.

A **dependency** is another component needed for software to run. A **prerequisite** is something that must already be present: compatible Python, OS facilities and the installed board SDK are examples.

**Python 3.11** is the host interpreter version contract for the packaged host path. It is not a model version or board SDK version.

**Alternative:** place all code in one monolithic programme or rely on a globally installed, continually changing environment. Those choices may simplify some deployment steps but make boundaries or reproducibility different. We use explicit packages and isolated host dependencies; no general claim of universal superiority follows.

# 4. The neural model: what learning means

## Neural network, weights, architecture and features

A **neural network** is a parameterised numerical function. It repeatedly combines numbers and applies mathematical transformations, eventually producing predictions.

**Weights** are adjustable numerical parameters. **Biases** are offset parameters used by many layers. **Architecture** is the arrangement of operations and connections; it describes the model's structure, not the learned parameter values.

A **layer** is a stage in the function. In a convolutional layer, small learned patterns are applied across image locations; this is **convolution**. Later combinations can respond to more complex appearance patterns.

A **feature** inside the neural network is a computed representation useful for prediction. It is not necessarily a human-named part, and it is not the same thing as an explicitly selected Shi–Tomasi tracking corner.

A **feature map** is a grid of these computed values. A **channel** in a feature map may represent a learned numerical response, not a red/green/blue colour channel.

An **activation** is a layer's output, or sometimes the nonlinear function used to produce it. **Nonlinear** means the complete model cannot be reduced to one fixed weighted sum of the original pixel values. It allows richer relationships to be represented.

**Explain it to anyone:** “The model is a large adjustable calculation. Training tunes its numbers so that images with the reviewed component states tend to produce the right labels and locations.”

The model does not need a manually written rule for every pin and shadow. It also does not acquire guaranteed common sense about electronics.

## YOLO11n and Ultralytics

**YOLO**, historically “You Only Look Once,” names a family of object detectors that predict detections from image features without a separate per-candidate image classification pipeline of the older proposal-based kind.

**YOLO11n** is the selected detector variant. The **n** denotes the nano-sized family variant. Nano does not mean zero cost or guarantee suitability for any particular defect.

**Ultralytics** supplies the model/training/export implementation used here. **PyTorch** is the underlying machine-learning framework used by this training path; a framework provides operations, tensor handling and mechanisms to compute parameter updates.

**Model lineage** means the ancestry of an artefact: which trained checkpoint and export it came from. Our compiled ELF has an inherited filename containing `yolov8`; that filename does not override the YOLO11n lineage.

### Alternatives

Other detector sizes/families, whole-image classifiers, segmentation models or anomaly detectors are possible. A larger network may offer more representational capacity but cost more memory/computation; it is not guaranteed more accurate on our data.

A whole-image classifier answers “what category is this picture?” without necessarily locating evidence. A segmentation model assigns categories to pixels. An anomaly detector looks for deviations from an expected distribution. These solve related but different problems.

The selected model is YOLO11n; this guide does not claim an exhaustive modern architecture comparison.

# 5. Define the learning problem: labels, classes and boxes

## Labels and class IDs

A **label** is a reviewed description attached to training/evaluation evidence. A **class** is one allowed prediction category. A **class ID** is its numerical index.

Our class order is fixed:

| ID | Stored name | Actual meaning |
|---|---|---|
| 0 | `IC_Fail` | IC missing |
| 1 | `Terminal_pass` | Terminal present |
| 2 | `IC_Pass` | IC present |
| 3 | `Terminal_Fail` | Terminal missing |

Numbers have no inherent semantic meaning. If ID 0 is decoded as IC present in one programme and IC missing in another, the system can be consistently wrong despite perfect numerical execution.

A **label contract** is the agreement preserving those meanings through dataset, model, compiler, decoder and UI.

## Annotation and ground truth

An **annotation** is a human-recorded mark/category. A **bounding box** is a rectangle enclosing the reviewed target region. A **polygon** uses multiple corners to describe a region more flexibly.

**Ground truth** means the reviewed reference used for scoring/training. The phrase does not mean annotation is infallible. Box extent can be ambiguous: should an empty terminal-site box include only pads or surrounding substrate? A precise evaluation must use an agreed, unchanged convention.

An **axis-aligned box** has sides parallel to image axes. Model boxes are represented that way before mapping back to the camera view. A rotated crop can make their source-view representation a quadrilateral.

## Why an explicit missing class?

No detection can mean blur, clipping, bad localisation, low confidence or an unseen appearance. It cannot safely mean missing by default.

We supply reviewed empty-site examples so the detector can predict missing-state evidence directly. It is still fallible, but the question is explicit.

**Alternative:** compare expected locations against detected present components and infer absence from the gap. That can be appropriate with reliable registration and a validated decision policy. It is not equivalent to our selected four-class detector.

# 6. Data collection, correlation and augmentation

## Dataset, sample, specimen, parent and sibling

A **dataset** is the organised collection of images, labels and related records. A **sample** is one example used by an algorithm or evaluation.

A **specimen** is a physical object. A **capture session** is a related recording period/setup. Many video frames can show the same specimen under nearly identical conditions.

An **original parent** is a source image from which variants are derived. **Augmented siblings** are those related variants. They are not independent new specimens.

Our prepared crop training pool had **90 reviewed original parents**, **450 images** and **900 boxes**. Five images per parent means base plus four variants, not 450 separately captured boards.

## Augmentation

**Data augmentation** creates controlled variations while preserving or appropriately transforming the labels.

Selected prepared variants included:

- **180° rotation:** reverse the image orientation and transform boxes accordingly.
- **Exposure variation:** alter image intensity to simulate some brightness variation; it does not reproduce every physical lighting effect.
- **Contained rotation/scale:** mild geometric variation that keeps reviewed targets inside the image.
- **Model-space blur:** mild blur after preparing the model-sized view; “model-space” names the image coordinate system, not blur inside model weights.

**Baked augmentation** means variants were saved as files. **Online augmentation** means random transforms are generated while the trainer loads images. Repeating both indiscriminately changes the intended distribution.

The selected trainer disables additional online geometric/colour augmentations for this baked pool.

## Train, validation and test

- **Training set:** examples used to update model parameters.
- **Validation set:** separate examples used for development decisions, such as choosing a checkpoint or operating threshold.
- **Test set:** separately reserved evidence for a final evaluation under an agreed protocol.

**Held-out** means not consumed for the relevant fitting/selection process. Independence is stronger than having different filenames.

**Data leakage** occurs when information from evaluation data influences training/development in a way that makes the score misleading. Closely adjacent video frames across splits can leak almost the same visual situation.

**Correlated data** share information: adjacent frames, augmented siblings or repeated views of one specimen. A thousand such images may not represent a thousand independent opportunities for failure.

Our historical reviewed diagnostic overlaps recording groups with training. That is why its precision/recall cannot be advertised as independent new-part production accuracy.

### Alternatives and limitations

More independent capture sessions, specimens, empty scenes and challenging conditions are preferable for qualification. Augmentation supplements data but does not generate actual new manufacturing variation, new defect physics or genuinely independent evidence.

# 7. Training, from errors to updated weights

## Prediction, loss and optimisation

During training:

1. Give the current model a batch of labelled images.
2. Compute its predictions.
3. Compare them with annotations using mathematical error functions.
4. Compute how parameter changes would affect those errors.
5. Update parameters to reduce the training objective.

A **loss** is a numerical penalty used to guide learning. A **gradient** describes how loss changes with a parameter. **Backpropagation** efficiently computes these gradients through the network. An **optimizer** chooses parameter updates using them.

The training objective can combine classification and localisation-related terms. It is not identical to the later business cost of a false acceptance.

**Explain it to anyone:** “The model tries, we measure how its answer differs from the reviewed answer, and a mathematical procedure adjusts its internal numbers to reduce that error.”

## Batch, epoch and iteration

A **batch** is a group of training examples processed together for an update. The selected training configuration uses batch size **8**.

An **epoch** is approximately one pass through the training dataset. **100 epochs** means the training procedure revisits the examples many times, not that we captured a hundred new datasets.

A training **iteration** often means one batch update. In a live worker, iteration instead means one pass through its processing loop. The context matters.

## Learning rate and reproducibility

The **learning rate** controls update step size. Too large can make optimisation unstable; too small can make progress slow. The selected script uses **AdamW**, an optimizer combining adaptive updates with a weight-decay mechanism.

**Weight decay** discourages uncontrolled growth of parameter magnitudes. It is a training regularisation mechanism, not image sharpening or a runtime confidence adjustment.

A **random seed** fixes the starting sequence for controlled pseudorandom choices. **Deterministic settings** request reproducible behaviour under supported conditions. They do not guarantee identical results across every hardware/software combination.

These terms explain the selected training script. We do not have evidence that each exact hyperparameter was exhaustively optimised.

## Checkpoint, `last.pt` and validation selection

A **checkpoint** saves model state so it can be resumed/exported. The `.pt` extension is commonly used for PyTorch model/checkpoint files.

Our selected candidate completed a fixed **100 epochs**, with validation deferred by owner decision. We exported the final **`last.pt`**. It was not a checkpoint selected because it had the best held-out score.

A filename such as `best.pt` must not be treated as evidence of good independent validation if that validation did not happen.

**Overfitting** means fitting the development examples better without corresponding reliability on new situations. Lower training loss alone cannot rule it out.

### Alternatives

- Select checkpoints using genuinely separate validation evidence.
- Stop when validation performance ceases improving: **early stopping**.
- Use a different optimizer, training duration or architecture.

Those are general alternatives. The selected fixed-length, validation-deferred procedure is documented; this guide does not retroactively add missing validation.

# 8. Export: turn a framework model into an explicit computation graph

## Graph, node, tensor and operator

A **computation graph** describes operations and how their outputs feed later operations.

- **Node/operator:** a mathematical operation such as convolution, reshape or sigmoid.
- **Tensor:** an array of numerical values carried between operations.
- **Edge in a graph:** a dependency connecting operations; not an image edge found by Canny.

**Export** records the model in a form another execution system can consume. It does not retrain the model or establish accelerator compatibility by itself.

## ONNX and ONNX Runtime

**ONNX**, Open Neural Network Exchange, is a standard representation of models/operations. An `.onnx` file records the graph and parameter data.

**ONNX Runtime** executes supported ONNX graphs, allowing us to compare reference and modified models on identical inputs.

An **opset** is a versioned definition of the available ONNX operations. The selected export uses opset 17. Supported operation versions matter to downstream tools; “it is ONNX” alone is not a compatibility guarantee.

A **static shape** is fixed in the exported contract, such as one 1280-square image. A **dynamic shape** allows specified dimensions to vary. The selected export fixes its dimensions; changing runtime input size is not automatically valid.

## Graph surgery, cut graph and fused export

**Graph surgery** means modifying a computation graph while preserving intended behaviour at an agreed boundary. It is not training with a scalpel; it is editing which operations are exported or how they are represented.

A **cut graph** exposes intermediate outputs, here the six raw heads before final detection decoding.

The export provenance uses **fused** as a name for the reference detector export with its assembled output path. That use should not be confused with our native input-fusion kernel. The word can describe different combinations of operations; always state which combination is meant.

## Parity and tolerance

**Numerical parity** asks whether two implementations produce matching or sufficiently close values on the same inputs. A **tolerance** is the allowed numerical difference.

The selected raw/fused FP32 comparison on three representative inputs found maximum box error about **0.000244 model pixels** and score differences around **1.4×10⁻⁷**.

**Scientific notation:** `1.4×10⁻⁷` means approximately 0.00000014. **Model pixels** are coordinates on the model's 1280-square input, not millimetres on the physical board.

Small errors support that particular export transformation. They do not establish equivalence after INT8 compilation or correctness on all possible inputs.

### Alternative

Keep final decoding inside the graph rather than expose raw heads. Historical in-graph sigmoid/decode variants were very slow in this workspace, but those experiments were not a complete benchmark of every canonical vendor export path. We should not generalise them into “decoding inside a model is always slow.”

# 9. Detection heads, grids, channels and stride

## Why six heads?

A **head** is an output-producing branch of a network. Our raw export has:

- Three box-prediction tensors.
- Three class-prediction tensors.

The corresponding three scales use spatial grids **160×160**, **80×80** and **40×40**.

A **multi-scale detector** makes predictions from feature representations at different spatial resolutions. Fine grids can support smaller structures; coarser grids represent larger contexts. That is an architectural capability, not a guarantee that every object size is detected.

## NCHW and NHWC

Dimension-order abbreviations:

- **N:** batch count.
- **C:** channels.
- **H:** height.
- **W:** width.

Exported **NCHW** box tensors are `[1,64,H,W]`; class tensors are `[1,4,H,W]`.

Compiler/runtime logical descriptions use **NHWC** equivalents `[1,H,W,64]` and `[1,H,W,4]`. Reordering axes is a representation change, not a new model prediction.

**Tensor depth** here means channel count, not the number of neural layers or physical object depth.

## Stride and anchor points

The grids correspond to **strides 8, 16 and 32** relative to the 1280 input. A grid step maps to that many input-image pixels.

For grid column `i`, row `j`, the decoder uses a reference centre `(i+0.5,j+0.5)` in grid units. Multiplying by stride converts to model pixels.

These **anchor points** are reference locations, not manually preset width/height **anchor boxes**. A detector described as anchor-free can still use grid-centre reference points in its decode mathematics.

Total reference locations:

`160² + 80² + 40² = 33,600`.

Each location has four class logits and 64 box-related logits. Most locations will not become retained detections.

## Logical versus physical stride

The word **stride** also means the distance in memory between successive elements/rows in an array. That **memory stride** is different from detector stride 8/16/32. “Four logical channels but padded physical stride” concerns memory, not the detector's scale.

# 10. Compile the model for the MLA

## What a compiler does

A **compiler** translates a programme/graph into an executable form for a target machine. For a neural accelerator it may map operators, schedule work, choose numerical representations and plan memory layouts.

Compilation is not training. It does not automatically improve predictions; it makes the learned function executable under the target hardware's constraints.

Our recorded compiler is **SiMa ModelSDK 2.0.0**, image build **`Palette_SDK_master_B240`**, targeting gen2 MLA INT8 execution.

The installed board SDK/runtime must support the artefacts, but its version is not inferred merely from the compiler image tag.

## Container, image and build

A **container image** packages a software environment. A running **container** is an instance of that environment. **Docker** is the platform used to manage these images/instances in the compilation workflow.

An image **tag** is a human-readable label; an image **digest** identifies particular content. A **build** is a produced software version or the process producing it, depending on context.

**Why use a recorded compiler environment?** It reduces uncertainty about which toolchain produced the executable. It does not mean every result will be bit-identical across arbitrary recompilations or that all host/driver differences vanish.

## Calibration, INT8 and numerical sensitivity

Calibration estimates ranges using representative input images, here **90 base TRAIN views**. INT8 means the compiled calculation uses 8-bit integer representations in the selected contract.

See the preprocessing guide for scale/zero point/rounding. The key system-level distinction is:

- Training adjusts learned parameters.
- Calibration estimates numerical ranges for deployment.
- Compilation creates target artefacts.
- Inference executes them.

**FP32** means 32-bit floating point. It is a reference numerical representation, not a promise of perfect real-number arithmetic. **Quantisation sensitivity** means the model's predictions are affected by the limited integer representation.

Our replay recorded a real missing-terminal score drop below the selected threshold. Therefore we cannot say compilation was exact just because input packing was exact.

## ELF and MPK

**ELF**, Executable and Linkable Format, is a binary format used for executable/object code. Our compiled-model file is named `yolov8_stage1_mla.elf`; its bytes are target artefact content, not ordinary Python source.

**MPK** is the model-package description accompanying this compiler path. The selected `yolov8_mpk.json` records tensor/transform/layout information.

**JSON**, JavaScript Object Notation, is a structured text format for names, numbers, strings, lists and objects. A `.json` file is data, not automatically executable model code.

An **artefact** is a produced file: checkpoint, ONNX, ELF, MPK, report or package. **Provenance** records where it came from, including input hashes, tool versions and checks.

### Alternative choices

Run the uncompiled model in a supported general-purpose runtime, compile a different precision or target, or change graph boundaries. These require their own compatibility and performance evaluation; changing a filename or array type cannot convert one contract into another.

# 11. Inference: call the model without teaching it again

## What `run(packed)` means

An **API object** called `SimaModelRunner` is configured using the model description and ELF. Calling **`run(packed)`** supplies the prepared byte buffer and obtains the compiled outputs.

A **buffer** is a region of memory holding data. **Packed** means arranged according to the compiler's physical contract, not compressed as video.

Inference computes predictions using current weights. It does not learn from the visitor's PCB automatically. A visible change in outputs as the plate rotates is a response to changing input, not live retraining.

The isolated compiled replay measured mean MLA execution around **3.80 ms**. This excludes much preparation, output interpretation, transport and rendering.

## Direct runner versus historical plugin graph

A **plugin** is a loadable component in a larger framework. Historical graph elements included:

- `simaaiprocesscvu`: a vendor preprocessing stage associated with the CVU/computer-vision unit path.
- `simaaiprocessmla`: vendor graph element for MLA processing.
- `simaaiboxdecode`: vendor box-output decoding stage.
- An encoder to generate annotated video.

The selected crop-serving path instead prepares input in software/native code, calls the runner directly, and decodes results in its own CPU-side code. Presence of an older graph in the repository is not evidence it is currently running.

**r33** is an older release identifier, not a processor model. **r2** in the selected production release is a release revision. A **release** groups a known set of software/model/configuration artefacts.

# 12. Decode accelerator output: unpack and dequantise

**Decode** is an overloaded word:

1. Video decoding reconstructs images from H.264.
2. Tensor/output decoding interprets numerical model outputs.

They are different jobs.

## Physical output layout

The returned output buffer is **2,688,000 bytes**. Its six heads have compiler-defined tiling, channel blocking and padding.

The three box grids have 64 INT8 values at each location. The four class values occupy a physical block of **16 channels**, with only the first four logically meaningful here.

Why padding? Hardware/compiler layouts often align work to fixed block sizes. Extra storage is not extra semantic classes.

For this contract:

- Box bytes: `33,600 × 64 = 2,150,400`.
- Physical class bytes: `33,600 × 16 = 537,600`.
- Total: **2,688,000**.

The logical useful count would use four class channels, not sixteen. Confusing logical depth with physical spacing makes the decoder read wrong locations.

**Unpacking/detessellation** finds the meaningful values and restores their logical order. **Dequantisation** converts signed integer levels back into floating-point approximations using each head's recorded scale and zero point.

A **signed byte** and an **unsigned byte** can contain the same eight bits interpreted differently. Reinterpreting bits is not the same operation as numerically clipping/converting them. Correct signed interpretation matters for logits.

**Alternative:** use general SDK inverse transforms for all outputs. They are the reference; our selected sparse path avoids transforming everything when most candidates will be discarded.

# 13. Logits, sigmoid, class scores and thresholds

## What is a logit?

A **logit** is an unbounded score before a probability-shaped transformation. It may be negative, zero or positive. It is not directly a percentage.

For each reference location, the model produces four class logits. The selected output names may contain `class_prob`, but the values are still raw logits; names cannot substitute for the actual contract.

## Sigmoid

**Sigmoid** maps a real value into the interval 0–1:

`score = 1 / (1 + exp(−logit))`.

**`exp`** means the exponential function. Useful examples:

- Logit 0 → score 0.5.
- Logit about 2.20 → score about 0.90.
- Logit about −2.94 → score about 0.05.

The class sigmoid is applied separately per class. Those four scores do not need to sum to one. This differs from the softmax used across DFL bins.

## Confidence is not guaranteed correctness

The UI's **confidence score** is a model output score. It is not independently demonstrated to mean “this component-state claim has exactly that percentage chance of being right.” That would require statistical calibration under relevant data and conditions.

Do not confuse **confidence calibration** with the compiler's INT8 numerical calibration; they are different tasks sharing one word.

## Threshold and operating point

A **threshold** is a boundary used to decide which candidates to retain. The selected class cutoff is **0.05**.

An **operating point** is the selected combination of thresholds/policies under which results are measured. Lowering the threshold often retains more true candidates and more false candidates; raising it often removes both.

0.05 does not mean 95% certainty, and it is not an independently validated production accept/reject threshold. It is the selected diagnostic operating point inherited by this operational baseline.

**Alternative:** choose an operating point against agreed false-accept/false-reject costs on independent data. That qualification has not been established simply by selecting a release called production.

# 14. Class-first sparse decoding

## Dense versus sparse

A **dense** calculation processes all positions. A **sparse** calculation processes a selected subset.

Our output decoder first reads class values for all 33,600 reference locations. It only reconstructs box distances for locations where any class score can pass 0.05.

**Score-gated** means the score decides whether later work is needed. **Candidate** means a potential detection not yet accepted after all filtering.

Why is this safe relative to the selected criterion? A location below the score cutoff cannot survive later score filtering anyway. Avoiding its box calculation does not remove a candidate that could pass that same cutoff.

It is not a learned early exit and does not raise confidence thresholds. It still reads class information across the grids.

## Why this mattered in our profiling

The original full unpack/dequantisation plus DFL work averaged about **246.46 ms**. The optimised sparse equivalent averaged **13.52 ms** in the recorded profiling comparison.

These are stage means for that comparison, not a universal runtime guarantee.

**Explain it to anyone:** “First ask which answers are even worth considering. Do the expensive location calculation only for those, rather than calculating thousands of boxes just to throw them away.”

**Alternative:** decode every box for implementation simplicity. It is a valid correctness reference, but the recorded path spent considerable time doing unnecessary work.

# 15. DFL: convert sixteen-bin distributions into box sides

## The name versus the runtime operation

**DFL** means **Distribution Focal Loss**, a name from the training formulation. At inference we are not computing a loss or updating weights. We decode the distributions the trained box head produces.

For each candidate, the 64 box channels represent:

- 16 values for distance to the left side.
- 16 for top.
- 16 for right.
- 16 for bottom.

A **bin** is one discrete possible level. Here the indices are **0 through 15** in grid-distance units.

## Softmax

For one side, **softmax** turns its 16 logits into nonnegative weights summing to one:

`p(k) = exp(z(k)) / sum(exp(z(all bins)))`.

The implementation subtracts the largest logit before exponentiation for numerical stability. This preserves the mathematical relative weighting while avoiding needlessly huge exponentials.

Softmax differs from independent sigmoid: these sixteen values form one normalised distribution for one side.

## Expected distance

An **expected value** is a weighted average:

`distance = sum(k × p(k))`, for k=0…15.

Suppose, illustratively, bins 3 and 4 have weights 0.25 and 0.75, with negligible weight elsewhere. The decoded distance is **3.75 grid units**, not necessarily an integer bin.

## From distances to a box

Take a stride-8 reference centre at grid `(10.5,20.5)` and illustrative side distances:

- Left 2, top 1, right 3, bottom 2.

Then grid-coordinate bounds are:

- Left/top: `(8.5,19.5)`.
- Right/bottom: `(13.5,22.5)`.

Multiply by stride 8:

- Model-pixel bounds: `(68,156)` to `(108,180)`.
- Width 40, height 24.
- Centre `(88,168)`.

The same bin distance at stride 32 spans four times as many model pixels as at stride 8.

## `xywh` and box representation

**xywh** names x, y, width, height, but x/y can mean centre or top-left depending on the function. Our decode first forms centre-based xywh; `detection_rows` converts to top-left-based xywh for OpenCV NMS.

A field name alone does not establish the convention. Mixing the two shifts boxes without necessarily producing a software error.

### Alternatives

Directly regress four distances or decoded coordinates; keep decoding inside the exported network; use a different detector formulation. These are model/compiler-boundary choices, not mathematically equivalent runtime shortcuts for the existing 64-channel output.

**Explain it to anyone:** “For each side of the box, the model distributes support across possible distances. We average those possibilities, then place the four sides around that grid location.”

# 16. Argmax, overlapping candidates and NMS

## Choose a class per candidate

**Argmax** means “the index of the largest value.” Our decoder assigns each retained reference location its highest-scoring class. It does not emit all four classes from the same location as independent detections.

Different locations can still predict opposing classes for the same component, which is one reason conflicts can appear later.

## IoU: Intersection over Union

To compare boxes:

- **Intersection:** area covered by both.
- **Union:** area covered by either, counting overlap once.

`IoU = intersection_area / union_area`.

Identical boxes have IoU 1; non-overlapping boxes have IoU 0.

Example: two boxes each have area 100 and overlap area 60. Union is `100+100−60=140`; IoU is about **0.429**.

IoU is a geometric overlap measurement, not a confidence score or a physical dimension measurement.

## Non-maximum suppression

**NMS**, Non-Maximum Suppression, reduces duplicate predictions:

1. Start with higher-scoring candidates.
2. Keep a strong candidate.
3. Suppress lower-scoring sufficiently overlapping candidates under the selected rule.
4. Continue through what remains.

**Class-aware** means compare/suppress within each class rather than treating all categories as interchangeable. This avoids automatically discarding a missing-class prediction just because a present-class prediction overlaps it.

Our NMS IoU threshold is **0.45**. The worker ultimately keeps at most **100 detections** per inspection. A **top-K** limit means retain up to K ranked results; here the final cap is 100.

## Two IoU thresholds with different jobs

- **0.45:** prediction-versus-prediction overlap in live NMS.
- **0.50:** prediction-versus-reviewed-box overlap in the historical scoring protocol.

They are not two settings for the same test. Changing one changes a different part of the system.

### Alternatives

- **Class-agnostic NMS:** suppress across classes, potentially hiding opposing evidence.
- **Soft-NMS:** reduce scores of overlapping candidates rather than immediately remove them.
- **Weighted box fusion:** combine related boxes under a defined rule.
- **No NMS:** simpler, but usually produces many duplicate candidates for this detector.

The selected implementation uses class-aware NMS. We do not have a recorded comparative study proving it optimal for all tasks.

# 17. Map detections back, then separate evidence from policy

## Model space and source space

A **coordinate space** is a defined reference grid. The **model space** is the padded 1280-square input; the **source space** is the original 1280×720 camera image.

The preprocessing retains an inverse geometric mapping. Postprocessing transforms the box's four corners back into source space. See the preprocessing guide for matrix composition and inversion.

**Overlay** means graphics drawn over an image, such as coloured outlines and labels. **Rendering** means turning image/graphics information into visible output.

## Why the board does not draw every inspection image now

The selected board path sends coordinates and metadata instead of drawing and writing an annotated JPEG per inspection. The host already receives video and can draw on its matched image.

**JPEG** is compressed still-image encoding. **Writing** a JPEG can include compression and storage work, not merely sending a few coordinates. Removing that work from the board's inspection critical path contributed to the recorded improvement from the snapshot path to coordinate publication.

**Critical path** is the sequence of work limiting when the next required result can complete. Moving work elsewhere only helps if it is no longer blocking that path and the receiving side has capacity.

## Findings versus reject policy

Our dashboard checks each component's available classes:

- Only present-class evidence → Present.
- Only missing-class evidence → Missing.
- Both → Conflicting.
- No usable evidence → Unknown.

A **policy** is the rule turning evidence into an action. It is separate from the neural weights and numerical decoding.

The UI does not simply choose the more reassuring class when both appear. It does not equate lack of detections with missing, and stale evidence is not a fresh pass.

This is not a calibrated per-site arbitration system or a tracked per-part industrial reject decision. A factory deployment would need those requirements and policies agreed separately.

**Explain it to anyone:** “The AI provides observations. We separately decide how to handle agreement, disagreement and insufficient evidence. A trustworthy interface must not make uncertainty disappear.”

# 18. Video transport: codec, protocol, packet and stream

## Resolution, frame rate and 720p

**1280×720** means 1280 image columns and 720 rows. **720p** is the common video-format shorthand, where p means progressive rather than interlaced presentation.

A **frame** is one video picture. **FPS** means frames per second; state which frames are counted—camera frames, decoded host frames, model calls or browser renders.

A **stream** is an ongoing sequence of media/data. **Bandwidth** is data-transfer capacity/rate. Compression reduces bytes transmitted, not necessarily processing delay to zero.

## H.264, encoding, decoding and passthrough

A **codec** defines how media is encoded and decoded. H.264 is the camera's video codec.

An **encoder** produces compressed video. A **decoder** reconstructs pictures. **Passthrough/forwarding** here means passing the original compressed camera video to the host without first drawing model outputs and re-encoding it on the board.

Video compression can use earlier/later related pictures. A **keyframe** provides a resynchronisation/reference entry point; not every arbitrary received packet is sufficient to reconstruct a view. The graph waits for a keyframe when appropriate.

## RTSP, RTP, TCP and UDP

- **RTSP:** controls a streaming session with the camera.
- **RTP**, Real-time Transport Protocol: organises media into packets with sequencing/timing information.
- **TCP**, Transmission Control Protocol: ordered reliable byte delivery; retransmission can delay later data.
- **UDP**, User Datagram Protocol: sends individual datagrams without the same delivery/order guarantee. Application code must handle loss/reordering where required.

Our camera graph requests RTSP over TCP. The board forwards RTP/H.264 video to the host over UDP. Coordinate metadata also uses a UDP socket in the selected publisher. These are different hops with different transport choices.

A **packet** is a unit of network data. A **datagram** is the message unit used by UDP. A single H.264 picture may span many packets; a packet counter is not an image counter.

A **port** is a numbered endpoint used to direct traffic to the right receiver programme. The selected video/metadata roles use ports 5010/5012. An **IP address** identifies a network interface/addressable destination; it does not identify a model version.

### Alternatives

Reliable result channels, message brokers, different video transport or one combined channel are possible. TCP avoids some delivery problems but can introduce waiting behind delayed data; UDP does not inherently guarantee low latency or complete evidence.

Our observed bounded runs are evidence for their conditions, not a proof that networking can never lose a result.

# 19. GStreamer terminology: graph, tee, queue, caps and appsink

**GStreamer** is a framework connecting media-processing elements into a pipeline.

An **element** performs a job: receive, depacketise, parse, decode, queue or send. A **pipeline/graph** connects elements. The `!` syntax in a GStreamer graph string links stages; it is not logical negation in that context.

Terms in our graph:

| Term | Meaning |
|---|---|
| `rtspsrc` | Source element obtaining the camera stream |
| Depayload/depacketise | Remove RTP transport wrapping to recover encoded media data |
| `h264parse` | Inspect/organise encoded H.264 into the expected stream representation; it does not reconstruct pixels |
| Access unit, AU | Encoded material corresponding to a picture-level access unit, rather than an arbitrary network packet |
| `tee` | Split a stream into branches |
| `queue` | Buffer and schedule a branch separately |
| Caps | Capability/format description, such as width, height and pixel format |
| `video/x-raw` | A media-type description for uncompressed video |
| `appsink` | A sink element from which application code can pull media samples |
| Sample | A buffer plus associated format/context information delivered to the application |
| `udpsink` | Sends data to a UDP destination |
| `sync=false` | This sink does not wait for its normal clock-scheduled presentation time; it does not guarantee zero delay |

**Python GI**, GObject Introspection, is the binding mechanism through which Python uses the GStreamer APIs here.

**Decoder ownership is exclusive:** another active graph cannot simultaneously claim this hardware decoder for a separate capture feed. More software branches are not the same as more independent hardware decoder instances.

## Bounded queues and backpressure

A **bounded queue** has a finite capacity. **Backpressure** means a slower downstream stage causes upstream work to wait or change behaviour. A **leaky/latest-only queue** discards some waiting work to keep recent data.

Our inspection appsink holds at most one waiting buffer and drops older waiting content. The compressed video and inspection branches are scheduled independently with their own queues. This does not mean absolutely no shared-resource interaction is possible.

**Alternative:** unbounded buffering can preserve more messages temporarily but can consume memory and make displayed evidence increasingly old. Infinite memory is not a real solution to a sustained rate mismatch.

# 20. Asynchronous publication, metadata and logs

## Synchronous versus asynchronous

**Synchronous** work blocks the caller until it finishes. **Asynchronous** work is handed to another execution path, allowing the caller to continue subject to the design's constraints.

Our **publisher** is the component sending inspection metadata to the host. It runs in a separate **thread**, a flow of execution inside the process.

A **process** is a running programme with its own operating-system execution context. A thread is not a separate computer and is not necessarily a separate CPU core.

The publisher has a queue of capacity one. If old metadata is waiting when a newer result arrives, it can replace the waiting item. That supports freshness, not an immutable record-delivery guarantee for every result.

## Metadata and coordinates

**Metadata** is information describing the inspection: sequence, times, crop status, class IDs, scores, geometry and source-frame fingerprint. It is not the image pixels themselves.

**Coordinate-only publication** means the board does not send a new separately rendered inspection image with every finding. It does not mean the host receives no video, and it does not mean metadata literally contains only coordinate numbers.

**JSONL**, or JSON Lines, stores one JSON record per line. It is useful for appending run evidence and analysing individual inspections. A **log** records events/results; logging can itself have cost and must not be confused with a guaranteed industrial audit system.

A **sequence number** helps order/identify generated records. It is not automatically a physical part ID.

## Monotonic versus wall-clock time

- **Wall-clock/Unix time:** a calendar-related timestamp, commonly seconds since a defined epoch. System clocks can be adjusted.
- **Monotonic time:** a time source intended not to jump backwards, useful for elapsed intervals within a process/system.

Clock names alone do not establish synchronisation between camera, board and host. Subtracting two unrelated clock readings can produce a misleading “latency.”

# 21. Match each result to the exact decoded picture

## PTS and why timestamps alone were insufficient here

**PTS**, Presentation Timestamp, indicates when a media picture should be presented on a media timeline. It is not inherently the camera exposure time, and some decoder output in this path lacks useful PTS.

A timestamp can be absent, expressed on a different clock or refer to a different stage. Matching by “the result arrived near this video frame” can attach findings to the wrong picture.

## SHA-256 and frame fingerprints

A **hash** is a fixed-size fingerprint computed from data. **SHA-256** is a particular cryptographic hash function producing a 256-bit result, often written as 64 hexadecimal characters.

The board hashes the full raw decoded NV12 bytes for the inspected frame. The host decodes the independently forwarded video and looks for the same fingerprint.

Matching fingerprints establish matching pixel content for practical purposes; it is not a physical capture timestamp. Identical repeated images also have identical content hashes, so this is content identity, not proof of a unique exposure event or unique part.

A **hash collision** would mean different data producing the same hash. It is not expected in ordinary SHA-256 matching here, but the more practical issue is different decoded bytes, missing frames, stale messages or duplicated content.

The host does not simply choose the nearest-looking image if a fingerprint is missing.

## Exact match, stale and disconnected

- **Exact matched:** usable result has matching decoded-image content.
- **Stale:** evidence has exceeded a freshness rule; the old content may be correct historically but is not fresh evidence of the current scene.
- **Disconnected:** a required communication/source path is unavailable.
- **Fail-closed presentation:** withhold a fresh-looking result when evidence is missing or invalid, rather than pretend everything is fine.

“Fail-closed” here describes data/display behaviour. It is not certification of a safety function or proof that a machine actuator is safely stopped.

## Alternatives

- Match by presentation timestamp if the complete pipeline preserves meaningful, consistent timestamps.
- Carry a trusted frame ID through both paths.
- Send each inspection image with its result.
- Place overlays on the latest live frame regardless of identity.

The last option is not acceptable evidence matching. Sending an image with every result is straightforward but adds work/traffic; the selected design reuses host-decoded video and exact content matching.

**Explain it to anyone:** “The answer travels separately from the picture. Before drawing it, we verify that it belongs to that exact picture—not just one that arrived at about the same time.”

# 22. Host decoding, browser rendering and the two views

## Browser, dashboard and loopback

A **browser** renders web interfaces. The **dashboard** is our inspection interface, not the neural model.

The host runs a small local **HTTP** service: Hypertext Transfer Protocol, used for web requests/responses. A service **bound to loopback**, such as `127.0.0.1`, listens on the host's own local interface rather than automatically exposing itself to the whole network.

A **URL endpoint** names a requested resource, such as status metadata or a frame image. It is not the same concept as a UDP port.

**PyAV** is a Python binding/library used with FFmpeg media functionality for receiving/decoding video in the host path. **FFmpeg** is a widely used media toolkit; its ability to decode a recorded clip is evidence of media decodability, not detector accuracy.

## MJPEG and canvas

**MJPEG** is a sequence of JPEG images used as a video-like stream. The camera sends H.264; the host can serve a browser view using JPEG images. Different stages can use different encodings.

An **HTML canvas** is a browser drawing surface. **JavaScript**, the browser programming language here, draws the source-image quadrilaterals/text on the matched inspection view.

The **live view** shows current available video. The **inspection view** shows the specific matched image for an inspection. These are deliberately separate semantics: one is recent viewing, the other is evidence tied to a model call.

**Semantics** means the intended meaning of the information. “This box belongs to this inspected picture” is a semantic guarantee, not merely a visual style choice.

## Render FPS versus decode FPS

Decoding 30 images/s on the host does not prove the browser displayed 30 distinct frames/s. Network delivery, JPEG encoding, browser scheduling, background-tab throttling and screen refresh can intervene.

The recorded reports do not establish physical camera-to-screen latency or a measured browser-render FPS guarantee.

**Alternative:** render annotations on the board and transmit encoded annotated video. That was an earlier route; it couples board drawing/encoding cost more closely to inspection. The current host-rendering path was measured as a performance improvement in its development context.

# 23. Packaging and deployment: make “the same system” mean something

## Source, executable, configuration and payload

- **Source code:** human-readable instructions.
- **Executable/binary:** compiled machine-targeted content.
- **Configuration:** data selecting behaviour and contracts.
- **Payload:** the collected files delivered for a run/deployment.
- **Deployment:** placing and configuring the selected software/model where it will execute.
- **Staging:** preparing a candidate deployment without automatically making it the operational default.
- **Promotion:** approving/selecting a candidate as the chosen operational baseline.

A **frozen/immutable release** is treated as an unchanged set of content. Editing a model/config inside it produces a different release identity even if the folder name stays the same.

## Manifest, hashes and provenance

A **manifest** lists expected files and identifying details. File **hashes** detect content differences. **Provenance** connects artefacts to their sources and generation/checking steps.

Our selected production release is `portable-vision-production-20261116-r2`; the clone-only payload packages required runtime assets inside the repository rather than relying on a sibling training directory.

A **repository**, or repo, stores project files/history. A **clone** makes a local copy of that repository. “Clone-only” here means required project payload is present in the checkout; it does not mean Python, OS and board SDK prerequisites magically disappear.

## Wheels, environments and pinning

A Python **wheel**, typically `.whl`, is an installable package distribution. **Offline wheels** are stored locally so dependency installation need not download those packages live.

An **isolated environment** keeps selected host Python packages separate from unrelated projects. **Pinned dependencies** specify particular versions rather than taking whatever newest version exists.

**Platform compatibility** includes operating system, CPU architecture, Python version and binary interfaces. A Mac arm64 wheel is not automatically usable on Windows x64 or on the board's Linux environment.

**arm64/AArch64** and **x64** describe processor instruction-set families/architectures. They do not by themselves specify performance or the number of cores.

## Integrity is not correctness or authentication

An **integrity check** asks whether content matches expected bytes. A matching hash does not prove the algorithm is accurate, the file source is trusted, or a security attacker could not replace both a file and an untrusted manifest.

**Credentials** are authentication material such as an SSH secret/key. **SSH**, Secure Shell, is used for authenticated remote control/file transfer in the launch workflow. Credentials are kept external rather than embedded in the shipped model/runtime payload.

**Rollback** means returning to a prior known release. A **fallback** is a preserved alternative used if the selected route cannot be used. Different fallbacks may require different flags/contracts; blindly swapping one file is not necessarily a valid rollback.

## Startup preflight and fail-fast

A **preflight** is a set of checks before starting the camera/run. **Fail-fast** means stop when a required assumption fails instead of continuing with guessed behaviour.

Checks include expected model/library identities, supported layouts/ABI and preparation parity. These reduce accidental deployment errors; they do not replace acceptance testing.

# 24. Sessions, workers, supervisors and lifecycle

A **session** is one bounded run with its own identity and evidence. A **worker** is the programme performing inspection. A **launcher** configures/starts it. A **receiver** accepts its outgoing video/results.

A **lifecycle** covers start, ready, running, stopping and ended/failure states. An **owned process** is one whose identity the launcher is authorised to manage; restarting arbitrary processes on shared hardware is not safe process management.

A **supervisor** monitors/starts subordinate runs according to policy. The opt-in summit host supervisor can renew confirmed-ended sessions; this is not the same as a qualified always-on board service.

The selected individual sessions have a **300-second maximum bound**. An **autostart service** would launch/manage work automatically at boot or under an OS service manager; that is not established merely by having a launcher script.

A **watchdog** checks progress/freshness and reacts when it stops. A **timeout** bounds waiting. A **retry budget** limits repeated recovery attempts. **Recovery** means restoring useful operation after a fault; repeated restart attempts without verifying cleanup can worsen resource conflicts.

**Soak testing** means operating for an extended period while checking stability/resource use and behaviour. A 30- or 60-second smoke is not an all-day soak.

**Opt-in** means explicitly enabled, not the default. **Offline-tested** means policy/code checks without the full live hardware path. **Board-qualified/Mac-qualified** means the actual relevant hardware/platform acceptance has been established; the current documentation keeps these pending where appropriate.

# 25. Performance language: know what each number measures

## Profiling and instrumentation

**Profiling** measures where execution time/resources go. **Instrumentation** is the code/timing records added to observe stages. A **bottleneck** is the limiting resource/stage for the relevant workload.

A **baseline** is the reference configuration for a comparison. An **iteration** of optimisation is a tested change/version. An **ablation** disables/removes a component to study its contribution. A **microbenchmark** measures a small isolated operation; a full-pipeline benchmark measures a broader path.

**Warmup** is initial operation before measurement stabilises—loading code/data or populating caches can affect early timings. A **cache** stores data for reuse. **Startup/shutdown overhead** is run time outside steady processing that still belongs in a whole-run denominator if reported that way.

**Memory bandwidth** measures how quickly data moves. **Zero-copy** means avoiding specified buffer copies across a boundary; our full pipeline is not zero-copy merely because a final packer fuses some operations.

## Throughput and latency

**Throughput** is completed work per time: inspections/s.

**Latency** is elapsed time from a defined event to another for an item. Always define the endpoints:

- MLA input ready → MLA output returned.
- Sample taken → worker result prepared.
- Camera exposure → rendered finding on screen.

Those are different latencies.

**Real-time** can mean “responsive enough for this application,” but **hard real-time** means specified deadlines must be met under stated conditions. Fast average throughput alone establishes neither.

## Mean, median, percentile, maximum and jitter

- **Mean:** arithmetic average.
- **Median/p50:** middle value; half of observations are on either side under the empirical ordering.
- **p99:** approximately the value at/below which 99% of observations fall.
- **Maximum:** largest observed value, not the largest value possible in future operation.
- **Jitter:** variation in timing, such as inter-frame arrival gaps.
- **Inter-arrival gap:** time between consecutive received items, not their individual acquisition-to-arrival delay.

**ms** means milliseconds, one thousandth of a second. A **nanosecond**, ns, is one billionth of a second; timestamp resolution does not guarantee timestamp accuracy.

## Our numbers and their correct interpretation

- Initial working crop-aware worker: about **1.51/s**.
- Instrumented baseline: **1.65/s**.
- Optimised snapshot confirmation: **7.99 processing iterations/s**, including 9 UNKNOWN iterations in that run.
- Coordinate/pose confirmation: **12.59 iterations/s**, including 8 UNKNOWN iterations.
- Final feature-ROI trial: **974 actual model calls / 61.05 s = 15.95/s**.
- Host decoded video in that final trial: **30.03 FPS**, a different branch and counter.

**Speedup** is a rate ratio for comparable definitions. `15.95/1.65 ≈ 9.67×`. Saying “roughly tenfold pipeline throughput improvement” is reasonable with the recorded caveats. It is not a tenfold improvement in isolated MLA execution.

`1/15.95 ≈ 0.0627 s` is the reciprocal throughput—about 63 ms per completed actual inspection on a whole-run average basis. It is not a measured 63 ms optical latency.

## Sequential, paired and controlled comparisons

**Sequential trials** run one configuration after another. The moving scene, refresh mix and UNKNOWN counts may differ.

A **paired identical-input comparison** applies alternatives to the same inputs. A **controlled experiment** tries to isolate the changed factor. **Causal attribution** means establishing which change caused how much improvement, rather than merely observing a difference.

Our bounded live development runs show observed performance, not a fully randomised identical-frame speedup for each individual change. Do not add stage savings from different experiments into an invented complete latency budget.

# 26. Accuracy language: what “right” means

## TP, FP, FN and matching

A prediction is matched against reviewed boxes under an agreed class/overlap protocol.

- **TP, true positive:** a correctly matched prediction.
- **FP, false positive:** an unmatched/incorrect retained prediction under that protocol.
- **FN, false negative:** a reviewed target without an accepted matching prediction.

A **matching IoU threshold** requires sufficient overlap, here **0.50** for the historical diagnostic. A prediction can have the right missing-state class yet count as a localisation failure if its box overlap is insufficient.

A duplicate prediction may become FP after one prediction has already matched a target. Exact matching details matter; scoring is not simply whether some similar box exists nearby.

## Precision and recall

`precision = TP / (TP + FP)`

`recall = TP / (TP + FN)`.

Precision asks: “Of the retained predictions, how many were correct matches?” Recall asks: “Of the reviewed targets, how many did we recover?”

The recorded compiled replay had **58 TP / 3 FP / 4 FN**:

- Precision: `58/61 = 95.08%`.
- Recall: `58/62 = 93.55%`.

These are **box-level** figures over that diagnostic evaluation, not a universal chance that a new circuit board will be correctly accepted/rejected.

## Coverage and conditional results

The crop evaluation located **31 of 32 source views**. **Coverage** measures how much of the eligible input set reached a required stage.

**Conditional on located crops** means the quoted detector result is scored on those successfully prepared inputs. It does not silently score the unlocated input as correct. Omitting failed preparation from the denominator can hide an important system failure mode.

## False acceptance and false rejection

At part level:

- **False acceptance:** accept a defective/nonconforming part.
- **False rejection:** reject a good/conforming part.

These are not automatically identical to detector FP and FN. For a missing-component class, a missed missing detection could contribute to false acceptance under some policy, but it could instead produce UNKNOWN and manual review under another.

A **part-level aggregation policy** combines evidence across frames/sites into one outcome for a distinct physical part. Our latest-only live demonstration does not establish a tracked part-level policy simply by producing multiple image detections.

## Qualification, acceptance and evidence limits

**Qualification** means demonstrating defined performance under an agreed scope and test protocol. **Acceptance criteria** are the conditions that must pass. An **operational baseline** is an approved configuration for operation; it is not a synonym for qualification.

**Independent specimens/sessions** provide evidence beyond near-duplicate development images. **Stress testing** exercises challenging conditions such as glare, occlusion, jumps, multiple objects and recovery faults. **Occlusion** means something blocks the view.

**Diagnostic** means useful for understanding behaviour; it does not necessarily mean representative enough to support a broad commercial accuracy claim.

Our historical replay is correlated development evidence. Quantisation differences, unlocated inputs and live uncertainty remain visible in the records. No honest single “system accuracy” percentage can be inferred from those counts alone.

# 27. Validation and verification are different questions

**Verification:** did we implement the agreed numerical/interface behaviour correctly? Examples: input bytes equal reference; output unpacking recovers expected tensors; hashes match packaged files.

**Validation:** does the system solve the actual inspection problem under its intended conditions? Examples: independent good/bad parts meet agreed false-accept/false-reject limits across allowed lighting and motion.

**Byte parity** verifies a numerical implementation boundary. **Export parity** verifies a graph transformation on tested inputs. **Geometry audit** checks selected crop/track geometry. None alone validates industrial inspection.

A **unit test** checks a small software unit with controlled input. An **integration test** checks connected components. A **hardware replay** runs saved prepared inputs on actual hardware. A **live test** includes camera/motion/network behaviour. A **smoke test** is a short basic-function check.

**RTP sequence gaps** indicate missing sequence numbers in observed media packets. Zero recorded gaps is useful transport evidence; it does not prove no other loss, no stale result, perfect rendering, or correct detection.

**974/974 matches at arrival** means each result in that recorded trial had its exact decoded frame available when checked. It is not a lifelong delivery guarantee.

**Audit** means a documented check/review of evidence. **Traceability** means being able to connect a result to its input, model/configuration and, for production, often a specific part/batch. A frame sequence number alone is not complete product traceability.

**Explain it to anyone:** “We need to prove both that the calculator follows its instructions and that those instructions answer the factory's real question. Those are different tests.”

# 28. Other industrial applications: explain the jargon before proposing them

These are prevalent machine-vision categories and potential customer projects. They are not extra capabilities hidden in this missing-component demo.

## Assembly completeness, orientation and variants

**Assembly completeness** checks whether all required parts are present. **Orientation** checks whether they face the intended direction. **Geometric alignment/registration** maps a product into a reference coordinate system. **Variant handling** applies the correct expected layout to each product version.

A detector plus registration may suit some tasks. Other tasks need explicit measurements or reference-layout comparisons. Camera access before an assembly is covered can matter more than model size.

## Controlled illumination and surface defects

**Illumination** is how the scene is lit. **Controlled illumination** deliberately chooses light direction, intensity, geometry and sometimes wavelength so relevant defects produce observable contrast.

A **surface defect** is a visible nonconformity such as a scratch, dent or moulding mark. **Segmentation** may locate its exact area. **Anomaly detection** may flag deviation from normal appearance without a separately learned category for every defect.

Reflective surfaces change appearance strongly with light/view angle. Better lighting can make a defect observable; a model cannot reliably inspect a feature that is never visible.

**Defect-size resolution** asks whether the smallest relevant defect occupies enough useful image samples. Pixel count across a field of view is a starting point, not a guarantee of optical contrast/detail.

## OCR, barcodes and deterministic content checks

**OCR**, Optical Character Recognition, converts text appearance into characters. **Barcode decoding** interprets a machine-designed pattern carrying data.

**Deterministic content/format checks** apply explicit rules: expected product code, allowed date format, required batch number. Recognising characters and deciding whether the recognised text is acceptable are separate stages.

OCR can read the wrong characters; format validity alone does not prove the printed content is correct. Customer acceptance needs both recognition and business-rule evidence.

## Metrology, calibration, distortion and telecentric imaging

**Metrology** is measurement science. A dimensional-inspection system must connect image coordinates to physical units with known uncertainty.

**Calibrated optics/camera calibration** establishes geometric parameters using reference measurements. This is different from INT8 calibration and from colour correction.

**Lens distortion** bends geometric relationships in an image. **Distortion correction** uses a calibrated model to compensate. Rotating a crop is not a substitute.

**Telecentric imaging** uses optical design that can reduce apparent magnification change with object distance over a specified range. It is useful for some dimensional tasks, but does not eliminate every measurement error or remove the need for calibration.

**Field of view** is the physical region the camera covers. Expanding it with the same sensor pixel count generally reduces samples available per unit of object length.

## Seal and adhesive-bead inspection

An **adhesive bead** is a deposited line of glue/sealant. **Continuity** asks whether it has gaps. **Width checks** measure whether its cross-section in the image has the required extent.

A visually continuous surface does not necessarily prove a leak-tight seal. Some applications need depth, pressure/leak tests or other measurements.

**3D/depth sensing** estimates distance/shape beyond a flat image. Different sensors expose different information and failure modes.

## Spectral sensing and grading

**Spectral sensing** measures light in selected wavelength ranges, potentially beyond ordinary RGB. A **wavelength** describes a colour/frequency component of light; materials can differ outside the visible range even when they look similar to us.

**Grading** assigns quality categories from agreed attributes such as visible size, colour or texture. **Texture** is the local pattern of appearance, not merely average colour.

Ordinary RGB can support many visible checks. It does not automatically identify hidden composition, contamination, sterility or chemical properties. Those may require other sensing or laboratory/process evidence.

## Robot guidance, pose and camera-to-robot calibration

**Robot guidance** uses visual observations to choose robot movement. **Picking** means grasping/selecting a physical object.

**Pose estimation** in robotics may mean 3D position and orientation. That is more than our crop tracker's constrained 2D movement estimate.

**Camera-to-robot calibration** establishes how camera coordinates map into the robot's physical coordinate system. A detected image box is not itself a safe robot-motion command.

## PLC, triggers, encoders, reject timing and MES

A **PLC**, Programmable Logic Controller, runs industrial control logic and interfaces with machine signals. It is not the neural model.

A **trigger** starts an action/capture when a condition occurs. A physical photoelectric sensor or controller signal can help associate an image with a particular passing part.

A mechanical **encoder** measures rotation/movement, useful for conveyor position or timing. This meaning differs from a **video encoder**, which compresses pictures.

**Reject timing** coordinates an actuator with the position of the part that should be diverted. A correct late finding can still reject the wrong part if timing/identity is wrong.

**MES**, Manufacturing Execution System, manages production operations/records at a factory level. **Integration** means connecting data/control meaningfully, not merely opening a network port.

**Safety controls** protect against defined hazards. A standard vision dashboard, uncertain classifier or fail-closed overlay rule is not automatically a safety-rated control system.

## Exposure budget, line speed and retention

**Exposure** is the interval in which the camera collects light. Longer exposure can improve signal but creates more motion blur for moving objects. **Exposure budget** is how much capture time is acceptable given motion/light/throughput requirements.

**Line speed** is physical production movement/rate. It is not necessarily video FPS or inspections/s. Converting between them needs product spacing, dwell time and part identity rules.

**Evidence retention** defines what records/images are kept, for how long and at what storage/privacy cost. Keeping every frame indefinitely is not a complete operational policy.

# 29. Why we chose things: the honest alternatives summary

| Choice | What evidence supports it | What not to claim |
|---|---|---|
| Blue seed + local Canny extent | Better target containment than tested Canny-only/colour-only variants on the reviewed development sample | Universal PCB recognition or production accuracy |
| Exact LUT/physical transforms | Reference comparisons and measured stage-time reductions | Every possible transform family was benchmarked |
| Class-first sparse decode | Same score criterion with reference-output checks and measured CPU savings | The neural network itself became ten times faster |
| Separate video and inference | Recorded independent viewing path while inspection remains slower | Every video frame is inspected |
| Coordinate publication/host rendering | Recorded throughput improvement and exact-frame matching | Metadata can never be lost or stale |
| Bounded LK/RANSAC pose reuse | Guarded implementation, tests and measured throughput | Tracking alone proves component presence |
| Native parallel8 packing | Byte parity and benchmark of scalar/NEON/worker-count alternatives | C++ or SIMD is inherently faster |
| Feature detector ROI + halo | Ordered point checks on audited frames and measured feature-stage reduction | We restricted inspection to favourable plate angles |
| Frozen payload/hashes | Checks that the selected files/contracts are used | Hashes prove model accuracy or safety |
| Modalix/YOLO11n/current thresholds | Selected implementation with recorded provenance/results | Exhaustive superiority over all hardware/models/thresholds |

Some alternatives require your decision before implementation. This guide describes them; it does not authorise changing hardware, model, settings, deployment or acceptance policy.

# 30. A terminology directory for the technical presenter notes

This directory points to explanations above or in the preprocessing companion. It prevents abbreviations from being understood only by association.

| Technical phrase | Read here |
|---|---|
| PCB, IC, terminal, footprint, observable fault scope | §1 |
| Detection/classification/localisation, classical CV | §1 and §4 |
| Modalix, CPU, GPU, MLA, gen2, TOPS, SKU | §2 |
| Edge/local inference, host, offline, runtime, serving | §2 |
| Python, NumPy, OpenCV, C++, OpenMP, native/kernel | §3; preprocessing §§18–19 |
| SDK, API, parser, package, configuration | §3 |
| ModelSDK, runner, MPK parser, transforms, `.so`, libgomp, ABI | §3, §10–11 |
| YOLO11n, Ultralytics, model lineage | §4 |
| Class IDs, reviewed labels, annotation, box, ground truth | §5 |
| Parent, augmented sibling, specimen/session, correlation | §6 |
| Augmentation, exposure, contained transform, model-space blur | §6; preprocessing §21 |
| TRAIN/validation/test, held-out, leakage | §6–7 |
| Weights, loss, gradients, backpropagation, batch, epoch | §4 and §7 |
| Checkpoint, `last.pt`, fixed-length training, overfitting | §7 |
| ONNX, graph surgery, cut/raw/fused export, parity, tolerance | §8 |
| Heads, NCHW/NHWC, tensor depth, grids, stride, anchor points | §9 |
| INT8/FP32, calibration, compiler, container/image/build | §10; preprocessing §15 |
| ELF, MPK JSON, artefact, provenance | §10 |
| Inference, packed buffer, direct runner, CVU/plugin graph | §11 |
| Physical/logical layout, blocks, padding, unpack/dequantise | §12; preprocessing §§15–17 |
| Logits, sigmoid, confidence, threshold/operating point | §13 |
| Sparse/dense, score-gated, qualifying candidate, early exit | §14 |
| DFL bins, softmax, expected distance, grid centre, xywh | §15 |
| Argmax, class-aware NMS, IoU, top-K | §16 |
| Source/model space, inverse mapping, quads, overlay | §17; preprocessing §13 |
| JPEG, critical path, findings/policy, Unknown/Conflicting | §17 |
| 720p, H.264, RTSP, RTP, TCP/UDP, packet/access unit | §18–19 |
| GStreamer/GI, decoder ownership, tee, caps, appsink | §19 |
| Latest-only, bounded queue, backpressure | §19; preprocessing §3 |
| Async publisher, metadata, thread/process, JSONL, sequence | §20 |
| PTS, timestamps, SHA-256, fingerprint/exact match | §20–21 |
| Stale, disconnected, fail-closed | §21 |
| Browser, HTTP, loopback, PyAV, FFmpeg, MJPEG, canvas, UI | §22 |
| UI | User interface: the controls/views a person interacts with; §22 explains ours |
| Pipeline semantics | Meaning promised by the stages/data; §22 |
| Payload, repository/clone, frozen release, staging/promotion | §23 |
| Manifest, hash, dependency/wheel, isolated/pinned environment | §23 |
| Platform prerequisite, arm64/x64, SSH/credentials, fallback | §23 |
| Preflight, lifecycle, worker/launcher/receiver/supervisor | §23–24 |
| Opt-in, watchdog, timeout, retry/recovery, soak/qualification | §24 and §26–27 |
| Profiling, baseline, instrumentation, stage means, warmup | §25 |
| Throughput/FPS, latency, jitter, arrival gap, p99 | §25 |
| Sequential/controlled/paired comparison, speedup, reciprocal rate | §25 |
| TP/FP/FN, precision/recall, coverage/conditional denominator | §26 |
| False accept/reject, part aggregation, diagnostic vs acceptance | §26 |
| Verification/validation, smoke/unit/integration/replay/audit | §27 |
| RTP gaps and matches at arrival | §27 |
| OCR, anomaly/segmentation, metrology, telecentric optics | §28 |
| Spectral sensing, 3D/pose/robot calibration | §28 |
| PLC triggers, encoders, reject timing, MES, safety | §28 |
| Minimum defect size, FOV, exposure budget, line speed, retention | §28 |
| HSV, morphology, contours/hull, aspect ratio, Canny/blur/L2 | Preprocessing §§5–9 |
| Shi–Tomasi/GFTT, pyramid/LK, RANSAC, similarity transform | Preprocessing §10 |
| Feature ROI/halo, confidence/time/motion guards | Preprocessing §10 |
| Perspective/homography/warp, semantic 180° ambiguity | Preprocessing §11 |
| Letterbox, bilinear interpolation, rounding, pad114 | Preprocessing §12 |
| Matrix/inverse/source coordinates | Preprocessing §13 |
| NV12/BGR/RGB, uint8/float32, normalisation | Preprocessing §§2–4 and §14 |
| Scale/zero point, LUT, tessellation/HWC, fusion, byte parity | Preprocessing §§15–19 |
| CLAHE, sharpening, calibrated undistortion, super-resolution | Preprocessing §20 |

# 31. One explanation you can use with anyone

“We first decide exactly which visible fault matters. We collect and review examples, then train a calculation to recognise those examples' categories and locations. We export that calculation, check the transformation, and compile it for the Modalix accelerator.

“During operation, the camera sends video. We select a recent picture, find and prepare the board's view, and ask the compiled model for candidate findings. Its raw output is still a large block of numbers. We turn scores into usable values, reconstruct boxes, and remove duplicate candidates.

“The findings travel separately from the video. The laptop checks which exact picture they belong to before drawing them. If evidence is absent, old or contradictory, the interface says that instead of inventing a pass.

“We measure each stage because the AI chip is only one part of the system. Our model calculation was already around four milliseconds; preparing inputs and interpreting outputs initially cost far more. Improving the surrounding work took us from roughly one and a half inspections per second to roughly fifteen to sixteen in bounded tests.

“That demonstrates a working, optimised inspection pipeline. Proving a factory's required accuracy, part tracking, reject timing and continuous reliability is a further application-specific qualification—not something we infer merely because the demo runs smoothly.”

## Sources and companion guides

- [Technical presenter notes](summit-presenter-technical.md): terminology and claims this guide explains.
- [Preprocessing deep dive](summit-preprocessing-deep-dive.md): detailed pixel/geometry/numerical preparation.
- [Non-technical presenter notes](summit-presenter-nontechnical.md): shorter visitor-facing narrative.
- `tools/train_crop_candidate.py`: actual fixed-length training, deferred validation, export and parity checks.
- `deployment/portable-v1/provenance/export-lineage.json` and `compilation.json`: selected model/compiler lineage.
- `deployment/portable-v1/runtime/launcher/latest_frame_stream.py`: actual stage order/runner.
- `deployment/portable-v1/runtime/launcher/latest_frame_graph.py`: actual media branches and transport.
- `deployment/portable-v1/runtime/launcher/fast_crop_inference.py`: sparse unpacking, sigmoid and DFL implementation.
- `deployment/portable-v1/runtime/launcher/coordinate_publisher.py`: async metadata queue/hash/UDP publication.
- `runtime/launcher/crop_geometry.py`: class selection, NMS and source mapping.
- `frontend/app.js`: component Present/Missing/Unknown/Conflicting presentation policy.
- [Production release](../operations/production-pipeline-20261116.md), [current status](../operations/status.md), [changelog](../CHANGELOG.md): release authority and recorded evidence.
- [Profiling](../operations/latest-frame-performance-20261116.md), [coordinate/pose](../operations/coordinate-browser-pose-20261116.md), [native packing](../operations/cpp-input-fusion-20261116.md), [feature ROI](../operations/tracker-feature-roi-20261116.md): measured optimisation comparisons.

This is explanatory documentation. No runtime, model, configuration, deployment or acceptance policy is changed by it.
