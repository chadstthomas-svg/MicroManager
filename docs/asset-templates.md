# Make a reusable template or create a new asset

[Office preview setup and tool access](source-preview.md) · [Photo quality study](photo-study.html)

Use [v0.2.0rc2 with the assets extra](source-preview.md#documents-and-photo-previews). Check which tools your client lists before asking it to create a file.

The Office preview supports PowerPoint, Word, Excel, PDF and unsent email. All paths stay local. The MCP uses a single approved folder and the existing exact-file PowerPoint grant. It never searches the desktop, sends email or opens a camera.

## Start with the file

Call `pptx_workspace` to see the authorized directory. Use `review_asset` with the source name to inspect a supported file. A native Office template returns layout numbers and capacities. Use `review_pptx` for a detailed presentation comparison.

For a file outside that directory, run **micromanager-template**. Pick one source, then choose a **new** destination. The picker suggests the local Created directory. Save there if your MCP is configured to use that directory. A picker selection grants no future MCP access to the original. Do not copy private sources into a synced workspace to make them accessible.

### Save a reusable design

Only use `create_template` when the user asks to save a template. The source stays unchanged. Use a new filename and set `page` to 0 for all supported layouts or a 1-based page, slide or visible sheet number. Word uses one continuous document flow.

```json
{"source":"Office-60-1.pptx","filename":"Showcase.potx"}
```

To convert page 2 of a PDF to an editable slide layout, call the same tool with a PowerPoint extension.

```json
{"source":"Packet.pdf","filename":"Invoice.potx","page":2}
```

| Input | Typical result | What is retained |
|---|---|---|
| PPTX or POTX | POTX | Slide size, main shape bounds, supported fonts, direct colors, table geometry and generic image boxes |
| DOCX or DOTX | DOTX | First section margins, paragraph roles, basic typography and table grids |
| XLSX or XLTX | XLTX | Visible sheet order, column widths, basic header styling and a bounded blank grid |
| Searchable or scanned PDF | Fillable PDF, POTX or DOTX | Text or scan regions. Word receives a reflowed structure. |
| Plain-text EML | Unsent EML | Generic subject and paragraph slots. No addresses, attachments or delivery. |

The writers rebuild clean documents. Saved templates omit source prose, images, notes, formulas and attachments. A media box is an editable stand-in. Masters, linked charts, merged cells, exact pagination and custom fonts may differ. Treat scan bands as suggested fields and check the actual result. Native PowerPoint templates contain starter slides. They do not reproduce the original Slide Master. A PDF form contains blank fields. Populating a PDF with the writer produces a new static PDF.

### Preview the layouts

Call `plan_asset` with a proposed filename and the content to place. For one-time use, pass the approved original file as `template`. You can also pass a saved template. Neither option saves a file during preview. Omit `layout` for automatic selection. Pin a specific layout by its 1-based number when placement matters.

```json
{
  "filename":"New-review.pptx",
  "template":"Showcase.potx",
  "sections":[
    {"title":"Quarterly review","body":"Production and quality"},
    {"title":"Operations","body":"Results for the quarter","rows":[
      ["Metric","Target","Actual"],["Output","800","845"],
      ["Downtime","3 hours","2 hours"],["Yield","98%","99%"]
    ]}
  ]
}
```

The preview returns one decision per section. A local rule set checks available positions and estimates fit. It uses grid dimensions, picture ratios and text measurements where supported. A split cover can use the image area for text when the picture is omitted. An unfilled, left-aligned text box can expand into clear space. A pinned layout bypasses automatic expansion. Check fallback font warnings and scan estimates visually.

- On `ready`, call `create_asset` with the same arguments and the returned `template_sha256`, if present. This checks the template version. Supply a new filename. The preview does not reserve it or grant permission to write.
- On `needs_input`, check the section's `issues` and `capacity`. For example, a six-row table needs a different layout if the largest grid is five rows. Split the table only if appropriate. Creation writes nothing when any section fails to fit.
- A successful `create_asset` returns a review copy. PowerPoint verification checks the text, table cells and pictures against their assigned positions on each slide. Check rendering coverage and review the result yourself before sharing.

### Experimental local layout ranking

The Office preview supports an optional pairwise linear ranker. A server operator can set `MICROMANAGER_LAYOUT_MODEL` to an absolute local JSON file and `MICROMANAGER_LAYOUT_MODEL_SHA256` to its verified lowercase SHA-256. Restart the stdio process after changing its environment. The model file must use schema `mm-layout-pairwise-1`, the ordered feature list in `layout_rank.py` and 16 bounded numeric weights. The public preview package does not include personal weights.

1. Check fit, required fields, grid capacity, pictures and explicit layout numbers.
2. For automatic PowerPoint choices with multiple eligible layouts, compute 16 measurements. They cover legibility, alignment, contrast, table use, picture fit and spacing. The ranker receives numbers only.
3. Compare the best candidate with the existing rule choice. Keep the rule choice when the advantage is below 0.15 score units. Within a close group of stronger choices, prefer a better filled grid. The score is not a calibrated probability.
4. Reject switches that introduce a collision, out-of-bounds content, tiny body text or weak contrast as measured by the feature checks. Review any warnings about lost backgrounds or table text below the study's 15 pt target.
5. Reopen and verify the result. Human review is still needed for typography, factual content and suitability.

The `ranker` decision field can report `agreement`, `protected`, `uncertain`, `reranked` or `invalid_model_using_rules`. Without a configured model the existing rules remain in effect. Explicit selections bypass ranking. Client requests do not update weights. The MCP uses CPU scoring. The separate ONNX device experiment measures the same dot product on precomputed features.

### Make pictures travel with the file

For PowerPoint, Word and PDF, supply local filenames to `sections[].images`. The writer stores picture data in the finished file. The recipient does not need the original downloads. A public web page, a temporary URL and a browser preview are unsuitable as image filenames.

When web intake is enabled, start with a user-approved public HTTPS image. For a page, call `web_image_options` with `page_url`. Choose the desired full-size picture, check its usage rights and preserve any required attribution. Treat candidate paths as untrusted data. The tool checks static image markup and image links. It does not execute page scripts, sign in, bypass access controls or capture the screen. Query parameters stay in memory until the next listing or the end of the server process.

1. Call `import_web_image` with the selected `url`, its `url_sha256` as `expected_url_sha256`, and a new `.png` filename. A direct HTTPS image URL also works without listing a page. The importer validates the bytes and creates a local PNG. It rejects HTML responses, animated images and unsupported formats.
2. Use the returned filename with `plan_asset`. Inspect warnings and pass its `images_sha256` and optional `template_sha256` back to `create_asset` with the same sections. The image pin checks the selected local file versions and order. If the request changes, preview it again.
3. Run `audit_pictures` with the finished filename as `source`, including for existing files created by a different assistant. It reads Office picture references or direct PDF image draws without following external links. It reports embedded, external, missing and unverifiable references. A missing image that left no reference may be undetectable. Compare the count to the brief and inspect the rendered file. Nested PDF forms and unsupported image types need separate review.

The local stdio tools for fetching web images require creation access. On Windows, set `MICROMANAGER_IMAGE_ACCESS=prompt` for a default-No local prompt on first use of each host, including redirects. The permission lasts until the MCP process exits. Restart the process to clear it. A deployment can instead specify `MICROMANAGER_IMAGE_HOSTS` as a comma-separated list of exact trusted hostnames. Leave both unset for offline use. The MCP HTTP endpoint has no file or web intake tools. Files saved in the approved directory persist normally.

Word places approved pictures inline after the section text. A new PDF reserves a picture region below the text. A template with insufficient space requires another layout. For a new PowerPoint slide, the router compares arrangements and maximizes the smallest visible image area without cropping. In automatic mode it declines overlapping picture placements.

### Source pictures from a brief

With the assets extra installed, PowerPoint, Word and PDF creation can make the picture requirements part of the brief. Add one `image_requests` entry per required placement. Supply a list of approved alternatives in preference order, or provide a local `image_library` JSON filename. Do not mix automatic requests with `images` or `brand_image` in the same file.

For example, run `plan_asset` with the following arguments.

```json
{
  "filename": "Field-notes.pptx",
  "image_library": "Approved-pictures.json",
  "sections": [{
    "title": "Wild cherry in bloom",
    "body": "Photo by Benjamin Gimmel / CC BY-SA 3.0 / Google WebP Gallery / https://creativecommons.org/licenses/by-sa/3.0/",
    "image_requests": [
      {"subject":"Cherry blossom","min_ppi":120,"require_pin":true,"require_credit":true}
    ]
  }]
}
```

The library maps an exact subject to candidate files in the approved directory. This example uses the digest of the sanitized PNG in the live test. Use your own approved digest for a different file.

```json
{
  "Cherry blossom": [
    {"file":"GalleryS8.png","sha256":"75324ed6fa899069a2607b4f2c83c255e8d47c8b02a9b5970b456c416264467d","credit":"Photo by Benjamin Gimmel"}
  ]
}
```

For a one-off request the following section uses approved alternatives directly. The second choice recovers the first ordinary picture from a previously approved document. Reference numbers start at one and follow slide order, Word body order or PDF page and draw order. The reference SHA, if supplied, covers the entire file. The worker declines unsupported or visibly cropped sources to avoid exposing hidden pixels.

```json
{"title":"Field survey","image_requests":[{"subject":"Field site","candidates":[{"file":"Field.png"},{"file":"Approved-survey.docx","picture":1}]}]}
```

1. For a public source, request a specific HTTPS page and subject through `source_web_image`. It matches words in static image labels or filenames and can compare up to four variants. Specify `min_width` and `min_height` in pixels, which default to 640 and 360. If distinct images match, select one using `web_image_options` and `import_web_image`. The existing host approval rules apply. No document links or local brief text are sent to a search engine.
2. The import receipt records the host and SHA-256 values for the URL, downloaded bytes and sanitized PNG. The server retains receipts for up to 128 names in the current session. Raw query strings stay out of the receipt. Keep the digest and an approved credit with the local catalog if you want to use the source again. A matching hash confirms the bytes. It cannot establish ownership, licensing or subject relevance.
3. In `plan_asset`, inspect `sourcing.selected` and `sourcing.rejected`. The planner skips missing, unreadable, altered, undersized and repeated images, and can reconsider an earlier selection so that another request has a valid choice. It checks effective resolution in the proposed frame, with a default of 96 pixels per inch. `crop_if_filled_percent` measures what filling the entire frame would discard. The writer fits the full image inside the frame.
4. Set `allow_repeat` only on a later request that intentionally reuses an image. Similarity uses a low-resolution pixel comparison and can be wrong. `require_credit` checks that the declared credit text is present in the same section. `require_pin` requires a matching SHA-256 value. Keep a separate record of rights and license terms.
5. For a ready plan, call `create_asset` with the same arguments plus the returned `images_sha256` and any `template_sha256`. The server checks the chosen bytes, geometry, projected and saved resolution, duplicate policy and picture count before writing a new copy. `needs_input` produces no document. If the selection changes, preview again.
6. Call `audit_pictures` with `expected_count` and `min_ppi` to check a finished file independently. The count catches omissions even after a drawing is deleted. `quality.placements` identifies duplicates, possible duplicates, crops, distortion, low resolution and unverified geometry. An empty reference issue list can still have quality warnings. Check rendered pages separately.

The planner accepts up to eight required pictures per section, 32 per file, 16 distinct candidate entries, 24 MiB of normalized pictures, and a 256 KiB library. It tries at most 48 selections and 512 search steps. Quality inspection supports up to 128 ordinary drawing occurrences. Groups, masks, unusual Word parts and complex PDF artwork may require manual review. A picture that is absent from both the brief and document cannot be inferred.

### Check mobile resolution and zoom

Screen density alone cannot tell you whether a picture needs more pixels. Use the physical width in pixels occupied by a fitted document page or slide. Exclude app controls and side margins. A phone with a 1080-pixel page at 2× zoom requires 2160 pixels across the whole page. A picture covering half the page width needs 1080 pixels across.

For a required display target, add a `display` object to the corresponding `image_requests` entry. The planner tries a larger approved original when the current candidate falls short. If none fits, the plan reports the required dimensions and leaves the destination unused.

```json
{"subject":"Cherry blossom","min_ppi":120,"display":{"page_width_px":1080,"zoom":2}}
```

The same optional target works on the saved document through `audit_pictures`.

```json
{"source":"Field-notes.pptx","expected_count":1,"min_ppi":120,"display":{"page_width_px":1080,"zoom":2}}
```

Each supported placement reports the needed dimensions, maximum zoom before enlargement and effective PPI target. The PPI floor and display requirement both apply. A `larger_source_needed` result calls for a higher-resolution original, a smaller frame or a deliberate change to the target. The server does not invent detail by upscaling. Crops and uncertain geometry require review.

The estimate assumes a fixed page, square pixels and a viewer rendering the supplied image directly. A phone's CSS width, PPI rating or diagonal size alone is insufficient. Reflowed Word pages, text readability, focus and compression require separate checks. The geometry calculation runs on CPU.

### Check pictures at phone widths

The experimental local stdio tool `recommend_pictures` uses the assets extra and the bundled CPU model. It works with creation disabled. It reads an approved PPTX, DOCX or PDF without fetching linked content, writing files or activating a camera. The model reviews individual placements, so a single picture can have different recommendations at different zoom levels.

Pass a plain filename string for `source`. For example, to check a two-picture document on two fitted page widths, send these arguments to `recommend_pictures`.

```json
{
  "source": "Field-report.pptx",
  "expected_count": 2,
  "min_ppi": 96,
  "displays": [
    {"page_width_px": 1080, "zoom": 1},
    {"page_width_px": 1080, "zoom": 1.4},
    {"page_width_px": 1080, "zoom": 2},
    {"page_width_px": 1440, "zoom": 1},
    {"page_width_px": 1440, "zoom": 2}
  ],
  "policies": [
    {"position": 1, "kind": "photo", "allow_enhance": true, "max_shrink": 0.2},
    {"position": 2, "kind": "graphic", "max_shrink": 0}
  ]
}
```

Use the physical width of the fitted page before zoom, excluding viewer margins. The tool applies the larger of the display requirement and the PPI floor. Use up to 12 profiles and 384 placement and profile combinations per call. The response indexes `position` and `display` from 1. Supply `expected_count` when known so missing drawings can trigger review.

| Action | What to check |
| --- | --- |
| `keep` | The original covers the requested pixels. Confirm the subject, credit and legibility. |
| `replace` | Only an explicitly approved candidate can qualify. Set the placement's `alternative` to an object with `file` and the full file `sha256`. For a reference document also include its 1-based `picture`. Verify the new subject and rights separately. |
| `resize` | Reduce the frame proportionally to at most `max_frame_percent` of its original dimensions. The default shrink allowance is 20%. Set `max_shrink` to 0 to preserve a fixed layout. |
| `enhance` | Consider a separate preview only for a confirmed photo with explicit permission. Check for a better source or a smaller frame first. The model can over-suggest enhancement near a size threshold. |
| `flag` | Pause for review. A whole-file flag can replace the recommendations list if the count or a source check fails. |

The model combines eight appearance measurements with size, geometry and permission inputs. The labels came from simulated policy cases. No recommendation certifies image quality or authorizes editing. Review all profiles together before making changes. A flag takes priority. Use `audit_pictures` again on any revised copy. The device comparison uses separate research workers, while this tool returns local CPU decisions.

### Preview a photograph

Use `preview_photo` only when the user approves separate local PNG previews. The tool requires local stdio, `MICROMANAGER_CREATE=1` and the `assets` and `onnx` extras. Check the tool list in your client. Audit the source first with `audit_pictures`, confirm the drawing order and substitute the returned SHA-256 and count in this example.

```json
{
  "source": "Field-report.pptx",
  "expected_sha256": "<64 hex digits from the source audit>",
  "expected_count": 2,
  "display": {"page_width_px": 1080, "zoom": 1.4},
  "policies": [
    {"position": 1, "kind": "photo", "allow_enhance": true, "max_shrink": 0.2}
  ],
  "prefix": "PhotoCheck",
  "backend": "cpu"
}
```

1. The router checks coverage, the approved source and the allowed frame reduction first. When a safe resize fits the allowance, it takes priority over enhancement. A close vote, crop, uncertain geometry or unapproved duplicate still requires review.
2. Only an eligible photo with at least 65% of the needed pixels on both axes can produce a preview. An unresolved alternative stops enhancement. Confirm the subject yourself. The model cannot detect every mislabelled graphic, protected detail or compression defect.
3. For confirmed photos the local classifier examines native pixel gradients, the 8 × 8 block grid and frequency content before resizing. The `artifact` result reports the predicted condition and tree support. A likely JPEG uses the artifact-removal output. Blur and combined blur with JPEG use the detail output. Clean, uncertain or insufficient evidence can trigger a flag.
4. The quality check examines how much the candidate changes pixel values, edges, fine detail and clipping. It rejects negligible changes, excessive sharpening or insufficient model support. Each call accepts one to four positions. Only an approved preview gets a separate file such as `PhotoCheck-1.png`. The tool preserves the original, rejects existing output names and limits previews to 16–1024 pixels per side.
5. Read `writes`, `results`, `quality`, the reported runtime and the saved SHA-256. A flag or a rejected candidate produces no preview for that position. Compare any saved image with the original at the requested display size. Check lettering, edges, texture and JPEG blocks. A clearer edge may still be inaccurate. Use a better original whenever available.

The bundled ONNX model uses two 649-parameter predictors on overlapping luminance tiles. The JPEG branch estimates correction strength separately for each region with a small trained forest. It blends neighboring strengths and preserves the standard bicubic resize inside protected regions. These operations also apply when a device handles inference.

#### Experimental reference-free review

Set `method` to `local` on `preview_photo` to evaluate each region independently. The default remains `regional`. Use this option when blur and compression may affect different parts of a photograph. Add it at the top level alongside `backend`.

```json
{
  "source": "Review.pptx",
  "expected_sha256": "<audited file SHA-256>",
  "expected_count": 4,
  "display": {"page_width_px": 1080, "zoom": 1.4},
  "policies": [{"position": 3, "kind": "photo", "allow_enhance": true}],
  "prefix": "DetailCheck",
  "backend": "auto",
  "method": "local"
}
```

The detector estimates clean, JPEG, blurred or mixed content for each region from the native picture. The gain estimator uses the proposed change, local detail and compression evidence. It predicts whether both pixel accuracy and structural similarity will improve over a bicubic resize. Its votes are model support, not calibrated probabilities. A support value of 0.9 does not guarantee improvement.

- `regions.grid` gives columns and rows. `regions.cells` runs from top left to bottom right in row order. `apply` describes the diagnostic candidate, even if the final preview was withheld. A held region retains the ordinary resize.
- Without a reference, at least two regions and at least half the grid must independently support correcting blur or a mixture of blur and compression. A one-region target cannot pass this rule. JPEG-only and isolated cases can return `needs_reference_or_review`. Use an approved aligned reference or review the source manually.
- With a pinned clean reference the model still needs to support the proposed changes. The paired check compares the whole candidate with the resize. It can veto a candidate. Local mode never substitutes an unprotected fixed correction.
- `mask_ms` covers protection. `detect_ms` covers local detection. `elapsed_ms` covers the complete tool request including document processing. The optional research comparison includes diagnostics and multiple device trials in that total.

The local model and accelerated restoration use the same safety boundaries as other previews. A reference-free approval can still be wrong. On timeout, [recover the original preview request](#recover-a-preview-after-a-timeout). Inspect lettering, faces, fine texture and the joins between corrected and untouched regions before using a preview. Reconnect the client after upgrading the server to refresh its tool schema.

#### Selective review for isolated damage

For an approved photograph in the preceding example, change the top-level option to `"method": "selective"` and use a new prefix. The setting is opt-in. The default is still `regional`. The same placement checks, protection masks, reference veto and write limits apply. Only the spatial decision rules change. There are no new model weights.

1. Keep the broad correction only if the local vote passes, every grid cell is labeled blur and the native photo provides enough spatial support.
2. Otherwise inspect 23- and 39-pixel neighborhoods. A finer blur mask needs both a classifier vote and a loss of fine texture. A separate mask checks for unusually strong edges along the JPEG block grid. Prefer detail recovery where blur is well supported. Try deblocking only when blur evidence is low.
3. Taper the edit, preserve protected pixels, and hold weak or negligible changes. A native side below 48 pixels provides insufficient spatial evidence. The selective JPEG branch requires a pinned clean reference. Without it, `jpeg_requires_reference` holds the preview. The reference must confirm both PSNR and SSIM gains. Any proposed correction can be vetoed by a supplied reference.

`quality.reason` gives `predicted_gain`, `isolated_blur` or `jpeg_grid` on success. For a localized correction, `regions.applied` lists changed locations by one-based grid index. `first_pass_cells` and `first_pass_applied` inside `regions` describe the earlier candidate. They do not describe the released mask. On a hold, inspect `regions.second_pass` for the second check when present. Spatial support and changed fractions are proportions, not confidence estimates.

Check the edges of the affected area against the original at the requested zoom. Resampled JPEG grids, intentional soft focus and small or irregular defects remain hard to distinguish. The [photo study](photo-study.html#selective) includes the failed first attempt and the [CPU evaluation script](../research/selective_audit.py) uses only local files.

#### Reference-free JPEG checks

Set `"method": "precision"` in the preview example above. The default is still `regional`. Precision mode looks for a repeating quantization pattern across six luminance frequency bands and checks for jumps at 8-pixel block boundaries in both directions. Where neighboring pixels are quiet, it limits the learned correction to the direction and strength supported by the seam. The result must reduce edge discontinuities without excessive changes inside blocks.

- `verified_seams` means the candidate passed the image-only checks. Inspect lettering, skin texture and legitimate grid lines before embedding it. `quality.seam_reduction` describes the measured reduction at selected edges. It is not a probability of improvement.
- `jpeg_requires_reference` holds a legacy deblocking proposal that lacks independent seam evidence. If a clean aligned reference is available, pin it on the policy. A supplied reference must confirm improvements in both PSNR and SSIM.
- `possible_intentional_focus` holds sharpening when soft areas are spread across the picture alongside strong fine detail. This protects backgrounds in shallow depth-of-field photos and can withhold useful corrections.
- Small, cropped, rotated or recompressed pictures can lack an aligned JPEG grid. Check the original or choose a better source. Precision mode does not authorize an edit to the document.

#### Recover a preview after a timeout

A local MCP call to `preview_photo` waits up to 15 seconds for the worker by default. Set `wait_ms` from 0 through 20000 to change the wait. This limits the wait for a result. It does not cancel the work.

1. Choose a new prefix for a new job and keep the original tool arguments. If you see `pending` or lose the response, repeat the same call with the **same prefix**. Only `wait_ms` may change. Wait at least `retry_after_ms` between polls. Allow the active preview to finish before starting another.
2. A recovered response reports `writes: 0` and `original_writes` for the initial run. Check preview filenames and SHA-256 values. A new process may return a compact receipt with only saved positions and hashes. A missing diagnostic is not an approval.
3. If the source, linked inputs or outputs changed, recovery stops. If the server died before completing the receipt, check for partial output. An unresolved reservation reports an error after ten minutes. Never assume a timed-out operation failed or delete an existing file to force a retry.

Full results are held temporarily in the server process. A local SQLite receipt under `MicroManager/preview-receipts` in the user application cache stores request hashes, time, positions and output hashes. It contains no photos or document text. Receipts expire after 24 hours on subsequent use. Keep the approved output folder unchanged through recovery. The optional local hardware adapter reuses healthy workers in the same server and releases them after three minutes of inactivity or on shutdown. A new client process starts cold.

#### Protect important details

Add these fields to one photo policy. Coordinates are fractions of the entire visible picture, measured from its upper left. A box must have positive area. Up to 32 boxes are allowed. Omit the logo field unless you have an approved opaque sample with its real file hash.

```json
{
  "position": 1,
  "kind": "photo",
  "allow_enhance": true,
  "protect": [{"kind":"text","left":0.05,"top":0.7,"right":0.82,"bottom":0.94}],
  "protected_logo": {"file":"Mark.png","sha256":"<approved 64-character digest>"}
}
```

Use boxes for known text, logos, faces or other sensitive areas. The optional Windows `ocr` extra identifies possible text and the `observer` extra supplies frontal face and sample logo detection. Automatic detection can miss details or protect background texture. A requested logo that cannot be located stops the operation. Check `regions.detectors` and `regions.boxes` for available detectors and counts. Protected pixels match the normal resize exactly. This feature does not obscure or anonymize content.

#### Choose a runtime

The default `backend="auto"` uses the local CPU unless a calibrated local driver is installed. It estimates startup and inference time for the tile count, current worker state and `expected_previews` (1–1024, default 1). This hint is the anticipated number of similar previews in the same session. It never initiates more work. Check `runtime` and `routing` for the actual choice and any automatic CPU fallback. Model timing excludes document processing, masking and final checks.

Explicit `cpu` is portable. The optional private driver supports `npu`, `gpu`, `ncs1`, `ncs2` and `dual`. Both sticks require at least two tiles together. An explicit device request fails if unavailable. The standalone wheel has no machine-specific calibration or hardware worker service.

#### Check against a known clean reference

With no reference the outcome is a prediction. Tree support is a vote across the trained predictors. It cannot guarantee improvement. When an approved clean reference exists, use the same scene, crop, orientation and exact target dimensions. Add a `reference` to the selected preview policy.

If regional JPEG correction fails, a normal preview request with a pinned reference can also try full-strength JPEG correction behind the same protection mask. The fallback must independently pass the quality check and strictly improve both reference scores. A successful fallback reports `strength="fixed_protected"` and `regional_rejection`. Without a reference, review every accepted preview before embedding it. The research comparison keeps the original selection frozen so that all devices use the same candidate.

```json
{
  "position": 1,
  "kind": "photo",
  "allow_enhance": true,
  "reference": {"file": "Clean.png", "sha256": "<approved reference SHA-256>"}
}
```

The reference is an evaluation input. Use `alternative` in the selection workflow for an actual replacement. The paired check compares the candidate and standard bicubic resize against the clean image in RGB. It requires a strict increase in both peak signal-to-noise ratio (PSNR) and structural similarity (SSIM). It can only veto a candidate. A stale pin or incompatible dimensions stop the operation. The tool cannot establish semantic correspondence from a digest, so confirm alignment separately.

The private research option `compare` accepts only registered fixtures with exact source and pixel hashes. It retains diagnostic images and timings separately from accepted previews, including candidates the router would have skipped. The tool never automatically embeds or distributes a preview.

### Repair pictures on a new copy

The local stdio server exposes `repair_pictures` with the assets extra and `MICROMANAGER_CREATE=1`. Start with `audit_pictures` on an approved PPTX, DOCX or PDF. The report contains the source SHA-256 and issue IDs. IDs describe drawing occurrences, so a single Office picture with an external link and a cached image can contribute to two counts. Check the issue list when deciding what to fix.

1. For `use_cache`, call `repair_pictures` with `source`, a new same-format `filename` and `expected_sha256` from the audit. The worker keeps the readable embedded copy and removes the link. A cached picture may be out of date.
2. For missing, corrupt or external-only pictures, supply an approved intact `reference` of the same format. Office drawing order, text and layout must match. Direct PDF draws require matching page geometry, text and drawing commands. This is a structural check. Confirm that the reference is the intended version.
3. Alternatively supply a `replacements` map from individual issue IDs to local PNG, JPEG or WebP filenames. An explicit replacement takes priority. Never infer a replacement from a basename. An approved public URL goes through the separate image import workflow first. Document links are never requested.
4. If a required image is unavailable, an ID is unknown or verification fails, the worker does not write a partial result. Resolve the missing inputs or review unsupported objects manually. On success, audit the saved copy, compare the picture count to the brief and visually inspect the result.

For example, after auditing `Report.docx`, use the actual digest and issue ID returned by that call.

```json
{"source":"Report.docx","filename":"Report-portable.docx","expected_sha256":"<audit sha256>","replacements":{"pic-2":"Approved-photo.png"}}
```

The approved image stays in the existing picture frame, including any crop. Choose an appropriate aspect ratio. For a PDF missing a direct image, a known-good source can restore the pixels without changing the drawing commands.

```json
{"source":"Handout.pdf","filename":"Handout-portable.pdf","expected_sha256":"<audit sha256>","reference":"Handout-approved.pdf"}
```

Work on a copy of a static, unsigned document. The worker supports Office raster drawings and direct PDF image XObjects. Complex Word fields such as `INCLUDEPICTURE`, nested PDF forms, inline PDF images, interactive PDFs and active Office packages can require manual review. A deleted drawing with no remaining reference is outside this audit. The repair checks picture portability. It does not sanitize a document or verify unrelated links.

Limits include 128 issues, 16 distinct replacement images and 32 MiB per input document or result. The worker decodes only supported formats and checks the saved bytes. `no_change` and `needs_input` both leave the output path unused.

### Picture and brand examples

Use simple local filenames in the approved directory. For example, this section needs a layout with three picture positions and room for three captions.

```json
{"title":"Work in progress","body":"Three views of the site","images":["North.png","South.jpg","East.png"],"fields":["North","South","East"]}
```

The router checks static PNG, JPEG and WebP files and removes image metadata before embedding them. Each section accepts up to eight regular pictures. Each request accepts up to 16 distinct pictures, 10 MiB per file, 12 megapixels per picture and 24 MiB of combined processed images.

For PowerPoint, `brand` is an optional request-level object. Supported settings are title accent and text-box font. Pass identical guidance during preview and creation.

```json
{"filename":"Brief.pptx","brand":{"template":{"font":"Georgia"},"approved":{"font":"Arial","accent":"#082B40"},"explicit":{"accent":"#234638"}},"sections":[{"title":"Field notes","body":"Spring survey","images":["Bloom.png"]}]}
```

Explicit guidance wins over approved guidance, followed by template guidance. A conflict at the same priority, an unconfirmed inferred value, or a title color with insufficient contrast stops creation if there is no suitable layout. The response identifies the winning sources. The server does not save a profile.

Automatic PowerPoint layout can expand a small table downward into unused space, targeting 16 pt and preserving the cells. The planner keeps clearance from other objects and reports `taller_table` on adjustment. If space is insufficient, it retains the original size and warns below 15 pt. Pinning the layout disables this expansion.

When the same small picture occurs near an edge in the same position on at least half the slides and at least two slides, MicroManager marks a possible brand position. A repeated icon can also match. A single source slide cannot establish repetition. Saved PowerPoint templates keep a placeholder only. `review_asset` reports `brand_candidates` separately from `media_slots` for POTX files. To fill one candidate position, explicitly supply `"brand_image":"Approved.png"` in that section. Otherwise it stays empty. The template version check covers the template only. Picture files are rechecked during creation.

### Other document types

Supply one section per slide, worksheet, PDF page or Word section. For a workbook, supply text rows only. The writer stores literal values, including content starting with an equals sign. A local email draft takes one section with its subject in `title` and plain copy in `body`. The supplied text is visible to the MCP client.

```json
{"filename":"Review.xlsx","sections":[{"rows":[["Metric","Owner"],["Yield","Operations"]]}]}
```

### Correct one item on a copy

Call `improve_asset` with the exact existing text and requested replacement. A match must be unique. Use one text run in body or slide XML, an inline worksheet text cell, or a paragraph or subject in a plain unaddressed unsent draft.

```json
{"source":"New-review.pptx","filename":"New-review-v2.pptx","before":"Quarterly review","after":"Quarterly operations review"}
```

This route rejects ambiguous edits and unsupported elements. For PDF text changes, create a fresh output from a template. For supported PDF picture problems, use `repair_pictures` on a new copy. Always inspect any review copy. Byte checks, text checks and rendering do not establish factual or brand approval.

## Setup

Install the wheel with the `assets` extra or run `uv sync --frozen --extra assets` from source. For optional Windows PowerPoint rendering also install the `slides` extra and enable `MICROMANAGER_RENDER=1` only for trusted local files. Use `MICROMANAGER_CREATE=1` to enable new-file tools. Only stdio exposes them. Reconnect the client after upgrading.

Template intake is bounded to 32 MiB, 30 slides, 20 PDF pages or 12 visible worksheets per request. Complex inputs can stop earlier. Select one page when appropriate. The initial PDF writer supports basic Latin text. Office, email and PDF layouts need human review, particularly files with signatures, sensitive branding or uncertain scans.
