# Prompts and Responses

## Prompt 1

> We'll work in SEMINAR 2 folder. Create an endpoint to change the resolution of Big Buck Bunny (FFmpeg in the backend) [AI_CONTEXT.md](file:///Users/juju/Desktop/04_QUART/01_Audio%20and%20video%20codification%20systems/LabsVideoCoding/VideoCoding-PolJulia/AI_CONTEXT.md)

## Answer 1

Implemented `POST /video/resize` in Seminar 2. It accepts an uploaded video and even `width` and `height` query parameters, sends the resize job to the FFmpeg worker, and returns the resized MP4. Added API tests for the endpoint; all 89 Seminar 2 tests passed.

