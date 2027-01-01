# Evaluation and reproducibility

## Baselines and scope

The baseline is FrameGlide Predict 2.2.5 Build80 (the Metal port, including its prior repeated-line correction), NOT current upstream 0.9.2 Windows D3D11 or Vulkan. The candidate is the complete Build81 standard SDR optical-flow path: nine-candidate ranker, long-range probing/refinement, confidence and stability passes, and ordered structural mapping/synthesis. These comparisons are not a neural-network-only ablation. Existing cut handling remains in both paths. Build81 does not replace the performance/prediction/HDR paths.

Device: Apple M1 Max, 24 GPU cores; macOS 15.8.1; internal 3456×2234 Retina, max 120 Hz, display-confirmed Metal callbacks. Local video standard mode, drawable 3200×1800, CAS 0.35, no brightness enhancement. Short live runs, not a physical input-to-photon measurement.

## Model and data separation

Procedural training scenes: train 1800, hard 900, cinema 1600, layers 1800. Validation: valid 240, reserve 300. Approximately 5.71M sampled candidate groups from training after filtering; 6700 optimization steps, checkpoint step 2800 chosen against valid/reserve, not the blind split. Input 20 features, one ReLU hidden layer of 24, one scalar. A shared output bias (one parameter) cancels in argmax; shader excludes it. The separate blind split has 480 scenes; new sizes, seed range 9100000–9100479, noise and varied occlusion/scale. These synthetic scenes have known endpoint flow and per-cell visibility/boundary labels. Real films were evaluation only.

Selected checkpoint validation candidate EPE (prior candidate → selected, px): valid 16.7805→12.1594; reserve 27.3393→21.2710; reserve boundary 36.1204→33.6827. This is the candidate-scoring validation, not the independent full-pipeline benchmark. A small portable scorer fixture consists of sampled reserve candidate features and CPU float32 scores. A deterministic sample from visible, nontrivial reserve candidate groups (4592 groups) independently recomputed from the stored synthetic feature arrays: 27.9201→21.5018 px; best available candidate 12.3173 px. This is a subset of validation and should not be described as a blind result.

## Actual independent benchmark

On 480 held-out synthetic triplets, use endpoints as inputs and evaluate the 0.5 phase against the omitted true middle frame. Both versions marked the same 19 pairs as cuts (excluded from EPE; included in image metrics). The per-scene CSVs contain EPE sums and counts, not per-scene EPE means. Aggregate by sum(error)/sum(count). Image metrics are frame means.

| Metric | Build80 | Build81 | Change |
| --- | ---: | ---: | ---: |
| Visible EPE px | 32.205 | 24.349 | -24.4% |
| Visible motion-boundary EPE px | 43.451 | 36.955 | -15.0% |
| Visible >40 px EPE px | 51.847 | 39.730 | -23.4% |
| Hidden-region EPE px | 76.379 | 76.220 | -0.2% |
| Luma MAE | 8.253 | 7.880 | -4.5% |
| High-gradient luma MAE | 24.046 | 23.779 | -1.1% |
| Bidirectional Canny mismatch, % | 43.691 | 42.537 | -1.154 pp |

Real video evaluation: 37,690 groups at 1280×720, from six videos including vehicles, people, blinds, and animation. Long animation sequences dominate the count. Use A/C as input, omitted B as target. High-gradient luma MAE 10.732→10.629, mean luma MAE 4.013→3.963, strong RGB mismatch 3.419%→3.409%, Canny mismatch 16.049%→16.170% (worse); real optical-flow labels are unavailable. These results do not establish universal contour repair. Original clips are not included; this is an aggregate-only report of user-local evaluation.

Two difficult 4K sequences with rapidly expanding vertical stripes were also checked at phases 0.2/0.4/0.6/0.8 (eight outputs). Vertical discontinuity pixels (central 60% height/95% width, adjacent rows RGB delta >12/255) 5.416%→0.0011% and 0.337%→0.0024%. Output was not byte-identical to either source/previous phase. No 120 fps truth is available for these phases; stripe position and dark-region details still failed in examples. At the first sample horizontal intensity mean also fell 4.995→2.915, so lower discontinuity alone cannot be interpreted as correct reconstruction. The exact eight outputs from the final precompiled Metal DMG matched the local Build81 validation outputs byte-for-byte.

## Performance

| Same device / measurement | Build80 | Build81 |
| --- | ---: | ---: |
| 720p offline source-pair GPU P50 / P95 ms | 3.01 / 5.31 | 8.51 / 11.31 |
| 4K sampled one-output GPU P50 / P95 ms | 10.23 / 17.59 | 13.22 / 24.47 |
| Native window 3072×1728 24→120 presented fps | 119.61 | 119.61 |
| Native window GPU P50 / P95 ms | 11.52 / 14.94 | 13.50 / 14.94 |

Six direct-video short tests on internal screen: Build81 118.33–120.00 presented fps, P95 gaps ≈8.33 ms, worst 25 ms. Final precompiled DMG recheck on the 4K stripe clip 119.70 presented fps (P95 8.33 ms; maximum 16.67 ms; 320 distinct generated source-time markers). These are timings of Metal implementation on the named hardware, not Windows or game performance. At UHD the wide search and ranker run one pyramid octave down; full-res input, baseline vectors and synthesis output are maintained. Recommend optimizing/removing candidate compute before any default adoption, and compare per-stage ablations on upstream GPUs.

## Reproduction

```sh
python3 verify.py
# Optional: recalculate the full recorded blind sample summary.
python3 training/score.py results/blind-build80.csv
python3 training/score.py results/blind-build81.csv
# With NumPy/OpenCV installed, generate new deterministic synthetic inputs and true flow.
python3 training/scenes.py /tmp/fxfg-rank-v6/synth blind
```

Original training used Python 3.12, PyTorch 2.16.0, NumPy 2.2.6, OpenCV 4.12.0. For new training use the same generator with `train hard cinema layers valid reserve`; capture the logged candidate features with the `TRAIN81` shader configuration as described in INTEGRATION.md. From the work directory containing `features/<split>/s*/vectors.rgba16f` and `synth/<split>/s*/truth.f16`, run `python3 /path/to/training/train81.py fit6 --hard --cinema --layers`. Full end-to-end rendering requires a compatible FXFG host; this experiment includes the new passes and porting specification, not FrameGlide's private app or baseline host. No claim of a turnkey Windows reproduction.

The data CSVs are inherited measured values from the local Metal engine. The portable verifier recomputes their aggregate and checks model arithmetic; the new shader sources and checkpoint were validated against the actual precompiled local release. The included synthetic generator's seed 8100000 produces byte-identical RGB and truth files compared with the original reserve fixture. No new upstream GPU execution has been performed.
