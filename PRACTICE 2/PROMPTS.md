# Practice 2 Prompts and Responses

This log contains only prompts and work related to Practice 2. Entries are chronological; each prompt is followed by a concise record of the response.

## Prompt 1

> okay, i need you to understand what the repo is about and read the pdf inside the practice 2 and try to copy all of the content of the seminar 2 folder into the practice 2 folder, so we have each seminar separated, so each can run alone.

## Answer 1

Read the Practice 2 assignment PDF and copied the Seminar 2 application, Docker configuration, dependencies, tests, and materials into `PRACTICE 2/`, retaining the Practice 2 assignment PDF. Added Practice 2 run instructions to the repository README and updated the root `AI_CONTEXT.md` with the project layout. Verified that the copied Compose configuration is valid.

## Prompt 2

> okay, we are going to work entirely on the practice 2 folder. i need you to always record the prompts i give you in the prompt md. now, the first task i need you to do is read the ai_context file and and improve it as it is asked in the pdf, make it more professional looking and improve the parts that you think could be imporved

## Answer 2

Reviewed the Practice 2 assignment and project files, then expanded the root `AI_CONTEXT.md` with the Practice 2 objectives, project architecture, engineering guidance, and Docker/test commands. The Seminar 2 prompt history was initially copied into this file, but has since been removed so this log contains only Practice 2 prompts.

## Prompt 3

> but i need the prompt file of this practice 2 to only contain the ones that refer to this practice. also, i want you to edit the ai context that is found in the root folder, besides the read me, do not create a new one inside of the seminar 2 folder

## Answer 3

Replaced the copied Seminar 2 prompt history with Practice 2-only entries, removed the separate `PRACTICE 2/AI_CONTEXT.md`, and updated the root `AI_CONTEXT.md` as the shared agent context with Practice 2-specific instructions. No AI context file was added to `SEMINAR 2/`.

## Prompt 4

> now, for the next task i need you to Create an endpoint to convert any input video into VP8, VP9, H.265 and AV1. be carefull and remember doing all your work inside the practice 2 folder

## Answer 4

Added `POST /video/convert` with a required `codec` query option (`vp8`, `vp9`, `h265`, or `av1`). The API validates the upload contains a video stream, uses codec-specific FFmpeg encoders and suitable WebM/MP4 output containers, preserves optional audio using Opus for WebM and AAC for MP4, and cleans temporary files. Added tests for all codec options, invalid codecs, empty uploads, and audio-only input. The API tests passed (39 tests), and a real one-second sample was converted through the Docker FFmpeg worker for all four codecs and verified with FFprobe.

## Prompt 5

> now i need to do task 3. i added to the folder the bick buck bunny video.  
> Encode BBB (20s) with the 4 codecs at the same bitrate  
> Measure: encoding time, file size and quality with VMAF (FFmpeg libvmaf)  
>  
> i need you to give me resulting charts and tables with each codec performance

## Answer 5

Benchmarked the first 20 seconds of `BigBuckBunny_320x180.mp4` with VP8, VP9, H.265, and AV1, using the source video bitrate (702,655 bit/s) as the common target and FFmpeg `libvmaf` with its default `vmaf_v0.6.1` model. Saved the performance table, CSV data, chart, and reproducible benchmark script under `PRACTICE 2/codec_wars/` and `PRACTICE 2/benchmarks/`. No codec trade-off analysis was generated because the assignment requires the student to write that part without AI.

## Prompt 6

> now i need to do the next task i am asked the following:
> Create an endpoint that generates an encoding ladder (e.g. 1080p, 720p, 480p, 360p) with bitrates you choose
> 
> Reuse your previous methods (inheritance, composition…), don't repeat code
> Justify your ladder: why those resolutions and bitrates?
> 
> give me the justification in your response in this chat, do not put it in the prompt response. be carefull and test all the endpoint capabiilities

## Answer 6

Implemented and tested the encoding-ladder endpoint, including profile handling, input validation, ZIP output and cleanup. The focused ladder tests passed, and the relevant full Practice 2 test suite passed.

## Prompt 7

> for the next task i need the following:
> Package your ladder as HLS or DASH (master playlist / MPD)
> Play it in a web player and show the quality switching between renditions
> Deliver: a video or GIF of the player switching quality

## Answer 7

Added HLS packaging with master and rendition playlists, served segments, a web player with manual and adaptive quality selection, and package deletion. Added API coverage and usage instructions in `HLS.md`. All 137 Practice 2 tests passed (2 skipped). No video/GIF was captured: Safari and screen capture are available, but the Docker daemon was unavailable, so no real HLS stream could be played for recording.

## Prompt 8

> [[PLAN]] okei, for the next part i need to create a proper frontend that looks and feels usable to use all the endpoints. i leave the language election to you, use the one you think is more suited for this matter. make first a working frontend, then we'll further tweak it together. remember to stay inside of practice 2

## Answer 8

Added a responsive browser dashboard served by the Practice 2 FastAPI app, with forms for the image, video, codec, ladder, HLS, and analysis endpoints, plus JSON output, media previews/downloads, and HLS player/package actions. Added frontend route and workflow-catalog tests. Changes are confined to `PRACTICE 2/`.

## Prompt 9

> https://github.com/polobrador/VideoCoding-PolJulia/issues/2#issue-7180404100
>
> for te next task, i need you to implement this new feature

## Answer 9

Implemented `POST /video/contact-sheet` with a default of 6 evenly spaced thumbnails and a validated range of 2–20. FFprobe supplies the video duration; the FFmpeg worker samples frames and tiles them into a downloadable JPEG. Added the endpoint to the Practice 2 frontend and tests for default/custom counts, validation, empty/audio-only inputs, missing duration, extraction and worker failures, cleanup, and OpenAPI documentation. The full test suite and live short-clip/BBB checks passed.

## Prompt 10

> i want you to evaluate the open pull request and write in the prompts md the review, i will then evaluate your insights and decide if i pull or not

## Answer 10

Reviewed open PR #3 (`Add video contact sheet endpoint`). Found one issue: when FFprobe reports a stream duration such as `"N/A"` while the container format has a valid duration, the endpoint fails to fall back to the format duration and incorrectly returns 422. No automated check runs or GitHub review comments were present at review time. No code changes were made as part of the review.

## Prompt 11

> For the next task, i need to refactor the whole code. Reduce and improve the code. then Measure before and after: lines of code (cloc), test coverage, complexity (radon). i want you to deliver the git diff --stat plus a resulting metrics table

## Answer 11

Refactored repeated video upload and cleanup into a shared job helper; separated video encoding/HLS, codec-battle, and FFmpeg-worker request logic into focused service modules; simplified worker dispatch; and fixed contact-sheet duration fallback when stream duration is `"N/A"`. The Practice 2 suite passed (159 passed, 2 skipped), and coverage rose from 83% to 88%. Radon average cyclomatic complexity improved from B (5.65) to A (4.02). The main and worker entry points shrank by 485 cloc code lines combined; the broader production-source count increased by 91 lines because extracted modules and regression tests add code.
