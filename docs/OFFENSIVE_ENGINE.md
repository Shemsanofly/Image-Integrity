# Offensive Engine — Attack Catalogue

The offensive module simulates controlled tampering on **copies** of registered images. It exists to
produce realistic modified samples for the defensive module to detect. It is not an exploit toolkit: it
contains no malformed-file exploits, payload embedding, or anything aimed at software other than this
application's own verification.

`GET /api/attacks` returns this catalogue with the full JSON Schema of every operation's parameters.

## Request format

```http
POST /api/attacks/{category}
Content-Type: application/json

{"image_id": "<registered image UUID>", "operation": "<name>", "parameters": { ... }}
```

## Outcome rules

| Situation | HTTP | Recorded? | `execution_status` |
|---|---|---|---|
| Unknown category or operation, or invalid/missing/extra parameters | 422 | No | — |
| Image (or replacement image) does not exist | 404 | No | — |
| Operation cannot be applied to *this* image (crop outside bounds, metadata on BMP, JPEG recompress on PNG, output too large, …) | 201 | Yes, no output file | `FAILED` |
| Registered original on disk no longer matches its registered SHA-256 | 201 | Yes, plus `ORIGINAL_INTEGRITY_FAILURE` audit event | `FAILED` |
| Output produced and decodes (checked in the isolated decoder) | 201 | Yes, output stored as a version | `SUCCESS` |
| Output produced but does not decode | 201 | Yes, version marked `is_decodable=false` | `CORRUPTED_OUTPUT` |

The rule behind this: a request the API cannot understand is a client error and is not an experiment.
An attempt that was understood but could not be carried out on that image is a legitimate experimental
outcome, and is recorded so that execution success rates (Milestone 5) are honest.

If an operation yields bytes identical to the original (e.g. removing metadata from a file that has none),
the experiment records `hash_changed: false` and `result_details.identical_to_original: true`.

## Experiment record (specification §6 mapping)

| Required field | Where |
|---|---|
| Experiment ID | `id` |
| Original image ID | `original_image_id` (and `replacement_image_id` for replacement) |
| Attack category | `attack_type` |
| Operation name | `operation` |
| Configured parameters | `parameters`: the validated values actually used, including defaults and generated seeds |
| Original SHA-256 | `original_sha256` |
| Modified SHA-256 | `modified_sha256` (null when FAILED) |
| Output file location | stored internally in `image_versions.file_path`; exposed as `output.download_url` (storage paths are never returned) |
| Execution timestamp | `created_at` |
| Execution status | `execution_status` (+ `error_message`) |

`result_details` additionally records: whether pixels were re-encoded, preserved metadata, output size,
dimensions, decodability, operation-specific facts (seed, removed segments, …) and duration.

## Operations

`output_quality` (1–100, default 95) appears on every pixel/geometric operation. It only affects lossy
source formats (JPEG, WebP).

### 1. Pixel manipulation — `pixel`

| Operation | Parameters | Notes |
|---|---|---|
| `set_pixels` | `pixels: [{x, y, color:[r,g,b]}]` (1–1000) | Exact for lossless formats; JPEG re-encoding perturbs the written values |
| `draw_rectangle` | `x, y, width, height, color, filled, outline_width` | Top-left corner must be inside the image |
| `draw_circle` | `center_x, center_y, radius, color, filled, outline_width` | Centre must be inside the image |
| `adjust_brightness` / `adjust_contrast` / `adjust_saturation` | `factor` 0–5 (1 = unchanged) | Alpha channel is never altered |
| `add_noise` | `noise_type` uniform\|salt_pepper, `amplitude` 1–128 or `density` 0–0.5, `seed` | Deterministic per seed; a generated seed is recorded |

### 2. Geometric transformations — `transform`

| Operation | Parameters | Notes |
|---|---|---|
| `crop` | `x, y, width, height` | Must lie inside the image and not equal it |
| `resize` | `width`+`height` **or** `scale` (≤10), `resample` | Output pixel count limited by `IIS_MAX_IMAGE_PIXELS` |
| `rotate` | `angle` (−360…360), `expand`, `fill_color`, `resample` | Multiples of 90° with `expand` use exact transposition |
| `flip_horizontal` / `flip_vertical` | — | |

### 3. Image replacement — `replace`

| Operation | Parameters | Notes |
|---|---|---|
| `replace` | `replacement_image_id` | Output is a byte-for-byte copy of another **registered** image. Both IDs are recorded |

### 4. Metadata manipulation — `metadata`

| Operation | Parameters | Notes |
|---|---|---|
| `set_fields` | any of `description`, `artist`, `copyright`, `software` (printable ASCII ≤512), `datetime`, `datetime_original` (ISO 8601) | See the format table below |
| `remove_metadata` | `keep_icc_profile` (default true) | |

| Format | Method | Pixel data |
|---|---|---|
| JPEG | Built-in lossless segment rewrite: replace/insert the APP1 EXIF block; removal drops APP1–APP13, APP15 and COM (keeps APP0/JFIF, APP14/Adobe, and the ICC APP2 unless asked) | Byte-identical (entropy-coded data untouched) |
| PNG | Built-in lossless chunk rewrite: `tEXt` (Description, Author, Copyright, Software, Creation Time), `tIME`, and `eXIf` if present; removal drops text, `eXIf`, `tIME` (and `iCCP` if asked) | Byte-identical (IDAT untouched) |
| WebP | ExifTool (optional dependency) | Unchanged |
| TIFF | ExifTool; removal deletes descriptive IFD0 tags and the EXIF/GPS/XMP/IPTC/Photoshop directories, because ExifTool refuses `-all=` on TIFF IFD0 | Unchanged |
| GIF, BMP | Not supported: no standard EXIF container (recorded as FAILED) | — |

Without ExifTool, WebP/TIFF metadata attacks are recorded as FAILED with an explanation. Known limitation:
re-serialising the JPEG EXIF block does not preserve an embedded EXIF thumbnail (IFD1).

### 5. Compression and format manipulation — `compression`

| Operation | Parameters | Notes |
|---|---|---|
| `jpeg_recompress` | `quality` 1–100, `subsampling` (4:4:4/4:2:2/4:2:0), `preserve_metadata` | JPEG sources only |
| `convert_format` | `target_format` JPEG/PNG/WEBP/BMP/TIFF/GIF, `quality`, `preserve_metadata`, `background` | Must differ from the source format. Transparency is flattened onto `background` for JPEG; GIF is palette-quantised |

### 6. Controlled binary modification — `binary`

| Operation | Parameters | Notes |
|---|---|---|
| `modify_byte` | `offset`, `mode` xor\|set, `value` | Single byte; offset must be inside the file |
| `truncate` | `keep_bytes` **or** `keep_fraction` | |
| `corrupt` | `byte_count` (≤100,000), `start_fraction`, `end_fraction`, `seed` | Each chosen byte is set to a different value; deterministic per seed |

Binary operations receive only an in-memory copy of the original's bytes, never a filesystem path, so they
cannot reach system files or the original. Some corrupted files still decode (decoders tolerate damage in
some regions); these are recorded as `SUCCESS` with a changed hash, which is the realistic outcome.

## Safety properties (tested)

* Originals are read into memory, never opened for writing, and stay read-only (`0444`) on disk. A test
  runs every operation on PNG and JPEG originals and compares them byte-for-byte afterwards.
* Outputs are written with exclusive-create under new random names in `storage/versions/`.
* Every output is checked by the isolated, resource-limited decoder before it is classified.
* Corrupted outputs are served as `application/octet-stream` attachments so browsers never try to render
  them.
* ExifTool runs on a temporary copy, with the user configuration file disabled (`-config ""`), a minimal
  environment, no shell, and a timeout.
