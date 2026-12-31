# Metal reference / integration order

This is a reference experiment, not a production SDK change. All 18 new production shaders under `metal/` are byte-identical to the Build81 sources. Merge only the provided entries into your binding table, not as a replacement. The host first constructs the normal FXFG bidirectional optical flow plus the prior line correction; this existing baseline path is not vendored here. Build80 used its previous trained periodic-line correction. A native port should begin by using upstream's own baseline vectors/line correction, then ablate the new passes before enabling any synthesis changes. Results may differ.

## Data layout

- Source color A/B at original resolution; two-channel luma pyramid L[0..N-1], full-resolution level 0, half dimension each level (rounded up). Standard uses RG16Float; the reference balanced path has RG8Unorm at levels 0–1 and RG16Float at higher levels. Scene-cut detection and base flow run first.
- Baseline V[i] = RGBA16Float, ceil(L[i].width/4) × ceil(L[i].height/4), xy forward / zw backward in that level's luma pixels. The cell center is at (4x+2,4y+2), clamped to the level size. All new output vectors use the same convention.
- Intermediate vector textures are separate read/write targets; do not alias input/output of a dispatch. Image/texture access and sampler declaration are in the shader signatures. For the generated synthesis shaders retain original FXFG 128-word parameter block (words 0 and 1 width/height, 2 and 3 pass parameters; phase fields already used by FXFG). New passes that use this block receive zero-filled shape words with prescribed width, height, and pass parameter below.
- Keep the existing cut guards and old paths for unsupported tiny/half-resolution/low-latency/forecast/HDR inputs. The tested reference restricted this to regular SDR, standard/balanced, min dimension >=160, no prediction or bounded live flow.

## Dispatch sequence

Dimensions below are logical dispatched threads, with groups rounded up as required. Non-reduction passes use 8×8 groups unless specified; the reduction/row kernels must use the indicated fixed threadgroup size. Use a single ordered compute command buffer or barriers between dispatches. Bind slots exactly as listed in `metal/bindings.json`.

| Kernel | Output format and extent | Dispatch / threads per group |
| --- | --- | --- |
| axis81 | path RGBA16F 512×6 | 512×1 / 256×1 |
| scale81 | scores RGBA32F 160×1 | 128×160 logical x, 1 y / 128×1 |
| trace81 | affine RGBA32F 1×1 | 256×1 / 256×1 |
| elastic81 | elastic RGBA32F 512×2 | 64×512 logical x, 1 y / 64×1 |
| ordered81 | mapping RGBA32F 512×2 | 256×1 / 256×1 |

At W×H >2,500,000 with at least five pyramid levels use work level k=1; otherwise k=0. raw is line-corrected V[0] for k=0, V[1] for k=1.

1. `probe81`: at L[3+k], output new transfer texture shaped like V[3+k]; dispatch transfer.width×128 by transfer.height; group 128×1.
2. `prop81`: for levels 3,2,1 (each plus k), read that level's luma, previous transfer, baseline V[level+k], output a fresh RGBA16F field the same size as V[level+k]. Supply shape(L.width,L.height,level,0). Use full grid.
3. `rank81`: bind raw, L[k], new ranked field, final transfer, ordered mapping; dispatch raw.width×raw.height. The shared scorer evaluates nine candidate vectors per direction, including prior, four farther neighbors, nearest/bilinear parent hypothesis, reverse-consistency proposal and zero. The normalized 20 features encode luma/patch/gradient errors, forward-backward consistency, neighbor support, texture, position/bounds, and prior/zero flags. When ordered anisotropic alignment is reliable, the shader uses its structural prior. This is not an end-to-end image model.
4. `polish81`: L[k], ranked, raw, polished, mapping. Repeat `conf81` then `stable81` for spacing 7,3,1; confidence is RGBA16F same vector dimensions, alternate separate fields, final spacing output final81. For stable pass set shape(L[k].width,L[k].height,spacing,0).
5. `assess81` reads final81,L[k], writes RGBA32F 1×1 assessment (256×1 / 256×1). `trust81` reads final81, raw, assessment, mapping and writes safe field. With k=1 use `lift81` at full finest grid using the line-corrected V[0] as raw plus L[0] and mapping. With k=0 the safe field is already finest.
6. Synthesis: `video81_flow` for uniform midpoint, `video81_pair` for paired uniform phases; `video81_phase_single` and `video81_phase_pair` for arbitrary phases. They extend the prior FXFG phase kernels with the ordered mapping texture appended to the original bindings. Preserve cut handling, phase weights and output lane mask. Non-ordered content uses the existing motion-vector composition path. On a non-Metal backend, first evaluate ranking/flow with original synthesis separately before porting structural synthesis; do not assume the complete result is transferable.

## Training feature logging

For capture, replace the production `axis81`, `ordered81`, `rank81` with `training/metal/` variants (merge that binding table) and compile rank with TRAIN81. Use level k=0, log groups where vector-grid x%4=1 and y%4=1. Additional RGBA16Float feature texture dimensions defined by integer-floor division `(rw+2)//4 * 54` by `(rh+2)//4 * 2` where rw,rh are grid dimensions. For each sampled spatial group, 9 candidates × 6 RGBA texels: candidate xy plus padding, then five float4 feature blocks. Direction rows alternate A→B/B→A. Read tightly packed float16 to the training script's `vectors.rgba16f` output; the labels are sampled from the known truth grid at offset 1 and stride 4. Shader variants retain sampling/feature arithmetic used during training. Do not log features in a real-time production path.

Re-export the selected JSON weights into the exact shader with:
```sh
cp metal/rank81.metal /tmp/rank81.metal
python3 training/export.py model/weights.json /tmp/rank81.metal
cmp /tmp/rank81.metal metal/rank81.metal
```
