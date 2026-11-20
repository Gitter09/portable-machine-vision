# Portable machine-vision project dossier design

## Goal

Create one standalone HTML research dossier that lets the owner later author a LinkedIn post, without drafting that post. It must narrate the portable machine-vision project's iterative path from the earliest available evidence through the latest documented update, preserve important quantitative evidence and limitations, and avoid internal operational details.

The repository documents the project from 2026-11-12 through 2026-11-18. It does not establish earlier project history. The dossier must call this the documented evidence window, not imply a complete origin story beyond it. The latest operational facts are date-bounded and may not reflect the live state on the day the dossier is read.

## Audience and voice

Technical reader who may turn evidence into public storytelling. Detailed and explicit, not promotional. Separate measured facts, interpretation, owner decisions, and unqualified claims. Do not generate a LinkedIn post or infer results absent from the sources.

## Document structure

1. Editorial cover with project scope, evidence window, and concise measured-state snapshot.
2. Project problem, objectives, fault scope, system constraints, and what the board/host each decide.
3. Inline SVG system-flow diagram from camera frames through training/export/compile/board inference and host presentation/decision.
4. Evidence-first chronological narrative, grouped by date and project phase:
   - initial model/head and decoder experiments; camera/framing and workspace split;
   - timestamp, transport, and tensor-layout debugging through r33;
   - historical labelled evaluation and controlled physical-state baselines;
   - false-positive diagnosis, site/crop experiments, reviewed labels, and crop-model work;
   - throughput optimization, exact-frame presentation, selected production package;
   - clone-only portability, Mac validation, dashboard/recovery/continuous operation, and isolated region/lighting/polling candidates.
5. Quantitative evidence tables with definitions and caveats adjacent to every important number. Keep video FPS, actual model calls/second, worker loops/second, frame-match ratios, box metrics, and candidate presence counts distinct.
6. Decision/failed-approach table explaining alternatives, evidence, and the reason for adopting or rejecting them.
7. Dated operational/package state, carefully distinguishing selected bounded production, the separately exercised continuous runtime, and experiments that remained isolated or offline.
8. Open qualification gaps and a concise “claims supported / claims not supported” section.
9. Source bibliography with human-readable document titles and section headings, not repository paths.

Use semantic HTML, native disclosure sections where they improve navigation through dense detail, a visible table of contents, and responsive inline CSS. Use self-contained SVG for architecture/timeline visuals only where it adds structure. Put direct numeric comparisons in tables rather than duplicate charts.

## Evidence and editorial rules

- Sort events chronologically by their dates, not by append order in the changelog.
- Cite per-experiment reports for measurements; use the changelog as chronology and status snapshots as date-bounded state evidence.
- Carry caveats beside their figures. Example: class-presence counts are not false-acceptance rates; pixel-hash frame matching is not detection correctness; video FPS is not model inference rate or optical latency.
- Treat confidence 0.05 as diagnostic, not as a production recommendation.
- Describe historical test results as correlated, small-sample, old-camera evidence; do not generalize 100% per-class results.
- Include negative results, superseded hypotheses, corrected handover claims, and unactivated candidates, clearly marked as such.
- Use the owner-confirmed class contract: the scope is missing components only; pass means present, not solder/electrical quality. State that the fourth physical state is absent from the reported baseline.
- Explain that the repository copied an SDK shared with a separate station; do not conflate the fixed station's worker with this project's runtime.
- Last documented updates in the sources are 2026-11-18; do not claim those processes or settings remain live now.

## Privacy boundary

Do not include IP addresses, network URLs, ports, hostnames, usernames, credentials, key fingerprints, commands, local/board filesystem paths, process IDs, session IDs/tokens, private evidence paths, or private Git identity/history details. Refer to machine roles (board, camera, host workstation) only. The source bibliography must not expose repository file paths; it may use page titles and headings.

## Visual direction

Evidence-first editorial dossier: calm paper-like reading surface, dark high-contrast opening, hard section bands, slate-blue accent, serif display headings plus monospace evidence labels. No gradients, no teal, no external assets/fonts/scripts. Inline SVG uses current theme colors. Accessible contrast, keyboard-native links/disclosures, responsive tables and diagrams.

## Acceptance criteria

- Exactly one deliverable HTML file at the repository root: `portable-machine-vision-project-dossier.html`.
- Works offline with no JavaScript, external stylesheets, fonts, images, or network calls.
- Contains the dated technical arc, project goals/constraints, meaningful failed and successful iterations, quantitative evidence, outcomes, tradeoffs, and unqualified work.
- Each material measurement has a source reference and a nearby definition/caveat.
- Operational identifiers and private detail classes above do not appear in the HTML.
- Browser inspection confirms rendered structure, navigation, diagrams, and responsive layout; static checks confirm embedded/self-contained content and privacy exclusions.
- No code, model, configuration, release, deployment, or behavior changes.