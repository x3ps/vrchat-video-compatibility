+++
title = "Guide"
description = "From a clean checkout to a local playback report. No world upload required."
weight = 4
+++

## Build from source

1. Clone the [project](https://github.com/x3ps/vrchat-video-compatibility). In the project root on Linux x86-64, use [Nix with flakes](https://nix.dev/) to generate the matrix. This downloads the source trailer, encodes the tracks with FFmpeg and verifies them. For an intact, previously generated set, append `--force` to replace it.

   ```sh
   nix develop ./dev -c python tools/generate.py --suite matrix
   ```

2. Restore the project's packages with [VRChat Creator Companion or VPM](https://vcc.docs.vrchat.com/vpm/source-control/). Use Unity **2022.3.22f1** with Worlds SDK **3.10.7**. Open `Assets/Scenes/VideoLab.unity` and wait for compilation.
3. Choose **Tools > Video Lab > Configure**. Select **Use GitHub Pages**, or enter the HTTPS directory containing the files, not a manifest or GitHub source link. The published directory is `https://x3ps.github.io/vrchat-video-compatibility/media/`. For a same-PC check only, run `nix develop ./dev -c videolab-serve` in a separate terminal and choose **Use localhost**. Loopback is not a server for other devices.
4. Review the [hosting catalog]({{< relref "hosting" >}}). For an unconfigured service, enter a stable, public HTTPS address on the listed domain, then choose **Save hosting URLs**. Leave it empty if none is available. The catalog and serialized scene can both be public: never enter passwords, signed URLs, private rooms or access tokens.
5. Choose **Build / replace Video Lab** and save the scene. Rebuild after changing URLs. Use **Build & Test** in the VRChat SDK with a local VRChat installation to test in the actual client. Unity Play mode and ClientSim can help check controls, not playback compatibility.

## URL permissions

GitHub Pages redirects `x3ps.github.io` to `x3ps.dev` for this project. Allow both hostnames where required. To isolate a redirect problem, compare the same file at `https://x3ps.dev/vrchat-video-compatibility/media/` using the manual URL field.

`x3ps.github.io`, VK, RUTUBE and many other services are outside the [VRChat trusted list](https://creators.vrchat.com/worlds/udon/video-players/www-whitelist/). Only for sources you trust, enable **Allow Untrusted URLs** in the client. For **Public** and **Group Public** instances the creator must also add the full hostnames to **Video Player Allowed Domains** for the world on the VRChat website, even for built-in URLs. Check the actual destination after redirects. A trusted page does not guarantee access to its media host. Android requires HTTPS.

## Run a comparison

- **Codecs** — select a clip and player. Start with `h264-aac-mp4`. Compare the frame counter, moving marker and original audio on AVPro and Unity. **Smoke** runs seven clips on both players; **Matrix** runs the whole set twice, one request at a time. Try an arbitrary link separately in the manual field; it is not a hosting test and is excluded from reports.
- **Hosting** — choose a group. Play one entry or explicitly start the configured group. Each request contacts an external service. Blank entries are skipped; live uses only AVPro. HLS here is on demand. A video page and a direct file are different tests.
- **Results** — compare the last attempt per pair locally, select a row and retry. Mark picture and sound separately: `?` unknown, `Y` yes, `N` no, `–` not applicable (e.g. picture for audio). Switch languages without restarting. Use **Stop** before changing a running test.
- **Diagnostics** — check the player, domain, phase, queue, startup delay, playback position and error. The queue spaces requests by at least 5.5 seconds, waits up to 20 seconds for startup and never switches players to hide a failure.

## Read the results

**Complete** means a 15-second clip reached its end event at 14 seconds or later. **Sampled** means playback advanced through a short 10-second check, not that the whole item played. **LiveStarted** means the live stream started and went 10 seconds without an error, not that it displayed a picture. None proves audible or visible output.

`EarlyEnd` is an early end; `Stalled` indicates no progress. `StartTimeout` and `EndTimeout` are local limits. A [VRChat player error](https://creators.vrchat.com/worlds/udon/video-players/) is not a diagnosis. Stops, missing tests and inapplicable pairs are not failures. Unknown observations are not negative votes.

## Troubleshoot

Compare a direct file with a page on the same player, then try the same URL in different instances. Check the output log and URL permissions. Reports of [certificate trouble](https://www.reddit.com/r/VRchat/comments/qx5nsl/video_players_wont_play_links_in_the_world/) and [instance differences](https://ask.vrchat.com/t/videoplayer-wont-work-in-just-b-club-4-0-sunset-bar/48287) are individual cases, not general explanations. Keep security checks enabled.

## Export and contribute {#export}

On Windows, start VRChat with [`--enable-udon-debug-logging`](https://creators.vrchat.com/worlds/udon/debugging-udon-projects/) before testing. In Diagnostics you can log the final snapshots again without replaying. Look for `output_log_*.txt` under `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat` ([official log instructions](https://help.vrchat.com/en/articles/9521522810899-where-do-i-find-my-output-logs-and-crash-dumps)). Logs may not be accessible on all platforms.

From the project root, substitute the log path and actual platform (`Windows`, `Linux`, `Android` or `iOS`):

```sh
nix develop ./dev -c python tools/report.py export "PATH_TO_LOG" --platform Windows --output generated/session
```

Keep `generated/session.json` and `generated/session.csv` locally if you prefer. They cover the last session and last recorded state per test and player. An export is not proof of authenticity.

To contribute, inspect the JSON **before** sending anything. Remove any personal data or private URLs. Never post raw logs. Submit only the reviewed JSON from a real client under `reports/` with a unique filename via a pull request. **Pull requests and report files are public.** The owner reviews submissions; only accepted reports contribute to [results]({{< relref "results" >}}). No CI, ClientSim or synthetic results.
