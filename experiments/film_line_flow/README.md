# Film Line Flow v1

This experiment refines bidirectional FXFG flow for repeated horizontal and vertical patterns such as blinds, railings and fences. It comes from FrameGlide Predict's Metal port of FXFG. The 24-feature network has two 16-unit hidden layers. The deployed parameters are in `model/flow.json`. The corresponding PyTorch checkpoint and training history are included.

## Metal integration

Use the files in `metal/` as a reference for porting the experiment into the native FXFG pipeline. The production Windows pipeline is unchanged.

1. Run `cinema_luma` in place of the balanced luma pass and build the regular FXFG pyramid and bidirectional vectors.
2. Run `cinema_gate` on the finest vector field. Dispatch a single group of 128 threads to write the 1 × 1 gate texture.
3. Run `cinema_line_profiles` with 96 groups of 160 threads and a 73 × 96 RGBA16Float evidence texture. Run `cinema_line_consensus` with two groups of 96 threads and a 2 × 1 RGBA16Float output.
4. Run `cinema_flow` over the finest vector field using the filtered luma, gate and line consensus. Write the output into a separate RGBA16Float texture of the same size and pass that texture to synthesis. Bind inputs in the order in `metal/bindings.json`. Continue using the existing scene-cut guards.

To reproduce the deployed shader from the JSON parameters:

```sh
python3 - <<'PY'
from pathlib import Path
from metalize import export
export(Path('model/flow.json'), Path('refine.metal'),
       Path('/tmp/film-line-flow-v1.metal'), 1.0, 2, 1, 3)
PY
cmp /tmp/film-line-flow-v1.metal metal/cinema_flow.metal
```

## Measured results

On the synthetic held-out feature set, mean endpoint error fell from 1.730 to 0.808 pixels. In a separate 18-clip synthetic render audit in FrameGlide using 1,152 intermediate frames, mean error in the masked line regions fell 28%. That render compared the complete enhancement pipeline, including filtered luma and grain processing. Wide-spaced blinds improved less and some scenes without fences got slightly worse. These results are from the Metal implementation and do not measure Windows runtime performance.
