# Reproduce the selective photo study

Use a fresh directory with a licensed local copy of the [DIV2K validation PNGs](https://data.vision.ee.ethz.ch/cvl/DIV2K/). The two ordered lists in [selective_audit.py](selective_audit.py) specify the files. Run from the repository root. The output directory must be new. It will contain photographs, model candidates, reference images and masks. Keep it private and outside your checkout.

```sh
uv run --frozen --extra assets --extra onnx --extra observer python research/selective_audit.py /path/to/DIV2K_valid_HR /path/to/new-confirmation
uv run --frozen --extra assets --extra onnx --extra observer python research/selective_audit.py /path/to/DIV2K_valid_HR /path/to/new-replay --replay
```

On Windows add `--extra ocr` to each `uv run` invocation to match the protection features used in this study. The script runs directly against the local model. It makes no network requests or changes to a client. Installing dependencies can require network access. Different fonts, OCR and face detectors or different imaging libraries can change the result.

## How to read the results

- `sources.json` records the input digests. Each 384 by 256 center crop supplies one reference. Resize to 288 by 192 and apply one of eight conditions. PNG containers hold decoded pixels even for JPEG cases.
- The controls include ordinary downsampling, uniform blur and JPEG qualities 18 and 38. Local defects include an elliptical blur, an irregular patch, a winding band and a blurred island surrounded by JPEG compression. The masks use a fixed pseudorandom seed per photograph.
- The two methods share the same ONNX outputs, local classifiers and protection masks. `predictions.json` records decisions and candidate SHA-256 values before scoring. References and synthetic damage masks are excluded from the decision functions.
- In `scores.json` count an approval as successful only if both RGB PSNR and mean channel SSIM exceed the bicubic resize. A tie on either metric fails. `selective` is the image-only prediction. `without_reference` applies the additional JPEG hold to that prediction. A paired preview requires both the prediction and a successful reference check. Count clean controls separately. A protected-pixel change stops the run. `outside` counts changed pixels beyond the simulated mask with a three-pixel halo for the three blur-only shapes. Changes on held candidates describe diagnostics only.
- Each set has 24 source photographs and 192 related cases. The final rule was informed by the replay set. Keep the confirmation set separate. The replay command tests the final rule on the earlier cohort. The discarded prototype is described in the [study](../docs/photo-study.html#selective).
- This CPU experiment measures the image decision in isolation. It omits document eligibility, startup and the private hardware workers. The live experiment used six documents with four placements each, drawn from the corresponding CPU cases. Those placements are a subset of the 192, not additional independent trials.

## Precision review

For the next 24 validation images, use the ordered `PHOTOS` list in [precision_audit.py](precision_audit.py). The same eight conditions, references and scoring apply. Use a fresh output directory.

```sh
uv run --frozen --extra assets --extra onnx --extra observer python research/precision_audit.py /path/to/DIV2K_valid_HR /path/to/new-precision
```

On Windows add `--extra ocr`. The script compares the deployed `selective` mode with `precision` without any clean reference at decision time. For approved cases only, sum `outside` and `changed` within each method for the three localized blur shapes. The script runs the **final focus safeguard**. The earlier, frozen comparison preceded that safeguard. Its 84 useful approvals and one error must be kept separate from the 80 useful approvals and zero errors measured on replay.

## Dataset credit

E. Agustsson and R. Timofte, NTIRE 2017 Challenge on Single Image Super-Resolution, Dataset and Study. R. Timofte et al., Methods and Results. CVPR Workshops 2017. The repository includes no dataset images.
