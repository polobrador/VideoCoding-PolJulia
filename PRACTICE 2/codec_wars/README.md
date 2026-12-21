# Codec Wars benchmark results

## Results

| Codec | Target video bitrate (kb/s) | Encode time (s) | File size (MiB) | Measured total bitrate (kb/s) | Mean VMAF |
|---|---:|---:|---:|---:|---:|
| VP8 | 702.7 | 12.47 | 1.54 | 647.4 | 91.76 |
| VP9 | 702.7 | 17.14 | 1.64 | 687.0 | 92.06 |
| H.265 | 702.7 | 11.45 | 1.66 | 695.2 | 97.13 |
| AV1 | 702.7 | 30.02 | 1.78 | 744.9 | 97.91 |

![Bar charts comparing encoding time, file size, and mean VMAF](codec_wars_performance.png)

## Method

- Source: `BigBuckBunny_320x180.mp4` (64,657,027 bytes).
- Segment: first 20 seconds at the source frame rate and resolution.
- Target video bitrate: 702,655 bit/s, taken from the source video's FFprobe stream metadata and applied identically to all four encoders with matching minimum and maximum rates.
- Rate-control buffer: twice the target bitrate for each encoder.
- Audio was excluded from every encode and quality measurement.
- Encoder speed settings: libvpx/libvpx-vp9 `deadline=good, cpu-used=4`; libx265 `preset=medium`; libaom-av1 `cpu-used=6`.
- Encode time is the wall-clock time for the FFmpeg encode command, including Docker Compose command overhead.
- VMAF was calculated by FFmpeg's `libvmaf` filter against the matching 20-second source segment using the default `vmaf_v0.6.1` model. Higher VMAF indicates closer perceptual similarity to this source.
- Output size is the complete encoded file size; actual total bitrate is calculated from file size and output duration. Encoder rate control can still produce different measured rates over a short clip.
- The Exercise 3 trade-off analysis is intentionally not included; the assignment requires the student to write that analysis without AI.
