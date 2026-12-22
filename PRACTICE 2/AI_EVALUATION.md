# AI Self-Evaluation: Practice 2 Refactor

## Iterations

We count **9 substantial implementation/test iterations** from the first refactor edit through the final full-suite run. 

1. Added a shared uploaded-video job lifecycle and migrated the first video routes.
2. Extended that lifecycle to HLS packages and migrated the other upload-based video routes.
3. Split FFmpeg worker request handling into parsing, command building, and execution paths.
4. Ran focused API/worker tests and corrected lifecycle integration issues.
5. Added parsed-duration fallback for FFprobe values such as `"N/A"` and a regression test.
6. Extracted HLS profile processing and multitrack validation into helpers.
7. Moved codec configuration and ladder logic into a video-encoding service.
8. Moved codec-battle processing into its own service and added focused tests.
9. Extracted worker request parsing, ran the full suite with coverage, and collected final metrics.

## Bugs and regressions

- **Confirmed introduced regressions:** None were identified by the tests run. The final suite passed with 159 tests passing and 2 skipped.
- **Bug found and fixed during the work:** Contact-sheet generation previously treated a stream duration of `"N/A"` as authoritative instead of falling back to a valid container duration. This was an existing defect observed during the earlier PR review. 
- **Residual risk:** Passing the current tests does not establish that no regressions exist. A full extensive Docker functionalities test was not performed.

## Were it got lost 

- It mainly got lost when trying to do the refactor, it was going in circles for some time trying to understand the best way to structure the new code. Also, in the encoding ladder it got lost trying to actually download the resulting videos to test if it was working correctly, which was of no use because it wasnt able to do it.


