# Prompts and Responses

## Prompt 1

> We'll work in SEMINAR 2 folder. Create an endpoint to change the resolution of Big Buck Bunny (FFmpeg in the backend) [AI_CONTEXT.md](file:///Users/juju/Desktop/04_QUART/01_Audio%20and%20video%20codification%20systems/LabsVideoCoding/VideoCoding-PolJulia/AI_CONTEXT.md)

## Answer 1

Implemented `POST /video/resize` in Seminar 2. It accepts an uploaded video and even `width` and `height` query parameters, sends the resize job to the FFmpeg worker, and returns the resized MP4. Added API tests for the endpoint; all 89 Seminar 2 tests passed.

## Prompt 2

> now, create an endpoint to change the chroma subsampling of a video.

## Answer 2

Added `POST /video/chroma`. It accepts an uploaded video and a `ratio` of `4:4:4`, `4:2:2`, or `4:2:0`, delegates encoding to the FFmpeg worker, and returns an MP4 with the requested chroma pixel format.

## Prompt 3

> perfect, now, create a new endpoint that reads a video and returns at least 5 relevant data. Use `ffprobe` to do it and return a JSON output: codec, profile/level, bitrate, fps, pix_fmt, duration…

## Answer 3

Added `POST /video/probe`, which runs `ffprobe` in the worker and returns JSON metadata for video, audio, and container streams, including codec, profile, level, bitrate, frame rate, pixel format, duration, and dimensions.

## Prompt 4

> Next, implement an endpoint that uses FFmpeg to cut a video into a 20-second video, extract three audio tracks (AAC mono, MP3 stereo with a lower bitrate, and AC3), and combine the video and all three audio tracks into a single MP4 file. Verify the final output using FFprobe in JSON format, ensuring that it contains exactly four streams: one video and three audio tracks.

## Answer 4

Added `POST /video/multitrack`. It creates a 20-second H.264 MP4 with AAC mono at 96 kb/s, MP3 stereo at 64 kb/s, and AC3 audio. It probes the input and final MP4 with FFprobe, rejects inputs without video/audio or 20 seconds of duration, and only returns the file after verifying one video stream and the three expected audio codecs.

## Prompt 5

> The multitrack endpoint is not working, it returned: `FFprobe validation failed: expected one video stream and AAC, MP3, and AC3 audio streams`.

## Answer 5

Made final stream validation independent of audio stream order and added the actual FFprobe stream types, codecs, and channel counts to validation errors for easier diagnosis.

## Prompt 6

> Great! Now it is working. To continue, create an endpoint that reads an MP4 and says how many tracks it contains, as well as the type and codec of each track.

## Answer 6

Added `POST /video/tracks`, which uses FFprobe to return the total stream count and each stream's index, type, and codec in JSON. Data streams such as QuickTime timecode are included; their codec is reported from the codec tag when FFprobe has no codec name.

## Prompt 7

> Now, build another endpoint that accepts an MP4 and generates a new video visualizing actual codec macroblocks and motion vectors over each frame. Verify that the visualization uses genuine codec data (not just a grid or optical flow).

## Answer 7

Added `POST /video/codec-visualization`, using FFmpeg's `codecview` filter with decoder-exported motion vectors and block partitioning. The endpoint preflights the input with FFprobe and rejects videos that expose no genuine motion-vector side data.

## Prompt 8

> The motion vectors are working correctly, however, there is no macroblocks visualization. Modify the endpoint to clearly visualize both actual macroblock/block partition boundaries (like a grid) and codec motion vectors, using genuine data extracted from the video rather than manually drawing a grid or substituting optical flow.

## Answer 8

Updated `POST /video/codec-visualization` to draw block outlines from genuine decoder-exported motion-vector block dimensions and positions, alongside the corresponding vectors. The worker does not use a fixed grid or optical flow. All 110 Seminar 2 tests passed.

## Prompt 9

> Now, create an endpoint that outputs a video showing the YUV histogram using FFmpeg histogram filter.

## Answer 9

Added `POST /video/yuv-histogram`. It uses FFmpeg's `histogram` filter in parade mode to visualize the Y, U, and V component histograms over time and returns the result as an MP4.

## Prompt 10

> Now, create an endpoint that returns the frame type sequence (I / P / B) and the size of each frame for a video. Call the endpoint GOP-explorer.

## Answer 10

Added `POST /video/GOP-explorer`. It uses FFprobe to return the video codec, ordered I/P/B frame-type sequence, each frame's compressed packet size in bytes, and timestamps.

