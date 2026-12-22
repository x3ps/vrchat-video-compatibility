# VRCVC — VRChat Video Compatibility

Compare AVPro and Unity on the same client. [English](https://x3ps.github.io/vrchat-video-compatibility/) · [Русский](https://x3ps.github.io/vrchat-video-compatibility/ru/) · [Setup & results](https://x3ps.github.io/vrchat-video-compatibility/guide/)

32 controlled clips, seven in Smoke, plus 28 hosting scenarios. A URL, player start, successful build or browser preview does **not** establish VRChat playback. Check the timeline, picture and sound separately.

## Reproduce

From the repository root on x86-64 Linux, with Nix flakes enabled:

```sh
nix develop ./dev -c python -m unittest discover -s tests
nix develop ./dev -c actionlint
nix develop ./dev -c python tools/generate.py --suite matrix
nix develop ./dev -c tools/build-site.sh https://x3ps.github.io/vrchat-video-compatibility/
```

Use `--force` only to replace an intact generated suite. GitHub Actions publishes only `generated/public/` from `main`. Work in short-lived branches and open a PR. Media are not tracked in Git. Pages has a [soft bandwidth limit](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) of 100 GB/month; for frequent runs, host your own copy.

[Restore VPM packages](https://vcc.docs.vrchat.com/vpm/source-control/) before opening the project in Unity 2022.3.22f1 (Worlds 3.10.7). Open `Assets/Scenes/VideoLab.unity`. To rebuild, generate Matrix first, make Python 3.11+ available to Unity (`python3` on Linux, `python` on Windows), then use **Tools → VRCVC → Configure**. Select **Use GitHub Pages** or run `nix develop ./dev -c videolab-serve` and select **Use localhost** on the same PC. Save hosting URLs explicitly, rebuild and save the scene. The scene and catalog are public: never enter private or signed links. For custom R2/Bunny domains, add the hostname to the entry's `domains` first.

For GitHub Pages, VK and RUTUBE, enable **Allow Untrusted URLs** only if you trust the source. Public and Group Public instances also require the creator to add full hostnames to **Video Player Allowed Domains**, including built-in links. Include both `x3ps.github.io` and `x3ps.dev`: GitHub redirects the project to [the account's Pages domain](https://x3ps.dev/vrchat-video-compatibility/). [VRChat rules](https://creators.vrchat.com/worlds/udon/video-players/www-whitelist/)

## Reports

```sh
nix develop ./dev -c python tools/report.py export PATH_TO_LOG --platform Windows --output generated/session
nix develop ./dev -c python tools/report.py stats
```

Use `--enable-udon-debug-logging` on PC. Keep exports local or review the JSON **before** proposing it in `reports/`. PRs and Git history are public. Never submit logs, personal data, private URLs, ClientSim or synthetic results. Only owner-accepted real-client reports contribute to aggregates; they are not unique people or proof of authenticity.

## Rights

[MIT](LICENSE) covers x3ps's original code only. Unity, VRChat, their assets, SDKs and dependencies remain subject to their own terms, including the [VRChat Materials License](https://hello.vrchat.com/legal/sdk). Restore SDK packages rather than redistributing them. The world uses SDK player components; the repository contains the lab's own Udon programs. External links may be community uploads, not official channels. No third-party hosting copies are mirrored.

[Big Buck Bunny Trailer](https://peach.blender.org/about/) © 2008 Blender Foundation / www.bigbuckbunny.org, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The generator uses seconds 8–23 with original audio, adds a frame counter, marker and credit, and transcodes/remuxes the clips. See [ATTRIBUTION.txt](https://x3ps.github.io/vrchat-video-compatibility/ATTRIBUTION.txt).
