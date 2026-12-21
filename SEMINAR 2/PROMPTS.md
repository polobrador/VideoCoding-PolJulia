# Prompts and Responses

## Prompt 1

> We'll work in SEMINAR 2 folder. Create an endpoint to change the resolution of Big Buck Bunny (FFmpeg in the backend) [AI_CONTEXT.md](file:///Users/juju/Desktop/04_QUART/01_Audio%20and%20video%20codification%20systems/LabsVideoCoding/VideoCoding-PolJulia/AI_CONTEXT.md)

## Answer 1

Implemented `POST /video/resize` in Seminar 2. It accepts an uploaded video and even `width` and `height` query parameters, sends the resize job to the FFmpeg worker, and returns the resized MP4. Added API tests for the endpoint; all 89 Seminar 2 tests passed.

## Prompt 2

> now, create an endpoint to change the chroma subsampling of a video.

## Answer 2

Added `POST /video/chroma`. It accepts an uploaded video and a `ratio` of `4:4:4`, `4:2:2`, or `4:2:0`, delegates encoding to the FFmpeg worker, and returns an MP4 with the requested chroma pixel format.

