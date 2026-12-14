# Orbit Store build

This independent build applies the Phase 1â€“2 changes to the checksum-pinned [Orbit Store 1.9.7 source bundle](https://github.com/saawant12/orbit-store-ps5/releases/tag/v1.9.7). The patch removes the global 11.60 package warning, keeps title-specific firmware guidance, and adds an adjustable download format order with FPKG first by default.

The [Build Orbit Store workflow](.github/workflows/build.yml) runs on pushes to `main` and supports manual runs from the Actions tab. It tests the browser, native app, backend download policy and bundled catalogue, builds both PS5 binaries, and verifies the contents of the TV package.

The build applies the reviewed [catalogue overlay](catalogue/refresh.json) on top of Orbit's bundled revision 107. The overlay records the source snapshots and provider metadata for new file options. It uses Orbit's original catalogue compiler and format. The current build identifies itself as service 1.9.15 and TV app 1.13.15 so it can take precedence over the previous bundled service.

## Generate a catalogue feed

From Linux or WSL with Python 3, a C compiler and OpenSSL development files installed, run:

```sh
bash ci/make-catalogue.sh ../orbit-store-1.9.7-source-bundle.zip catalogue/refresh.json ./out/catalogue-v8.enc 109
```

Use the reviewed overlay containing your catalogue changes. Choose a revision higher than the latest one the PS5 has loaded when publishing changed content. Upload the validated file to a direct HTTPS URL. In the paired browser, choose **App settings â†’ Game catalogue**, paste the URL and select **Save catalogue URL**. This updates the PS5 service shared by the browser and TV app. Future revisions can be published at the same URL and picked up with **Refresh catalogue** or the regular check.

If you publish the feed from this GitHub repository, use the `feeds/` directory. A push containing only feed files skips the application build.

For a private feed, you can enter an optional local IPv4 address alongside the catalogue URL. Orbit uses that address for the connection and checks HTTPS against the hostname in the URL. Refresh is available as soon as the current request finishes, subject to any retry delay returned by the feed server.

Use [Custom catalogue](catalogue/CUSTOM-CATALOGUE.md) to add personal releases or export a full feed to JSON for inspection. **Game catalogue** reports which base feed is active and the latest refresh outcome. **Logs** shows recent service events in the paired browser.

Download `PPSA99177.zip` or `PPSA99177.exfat` directly from **Artifacts** on a successful **Build Orbit Store** run. The full build artifact also contains the PS5 service ELF, TV app FFPKG, app ZIP, exFAT image, catalogue feed, checksums, package verification report, and corresponding source bundle. Artifacts are kept for seven days. The source bundle contains the patched application source and the pinned dependency sources and notices. These are independent CI builds for evaluation. Consult the bundled `THIRD-PARTY-NOTICES.md` and upstream [build notes](https://github.com/saawant12/orbit-store-ps5/releases/tag/v1.9.7) before redistributing them.

## Catalogue capacity and exFAT

Version 1.9.15 sizes option and favourite storage dynamically. The v8 parser keeps feed order and validates duplicate IDs, platform consistency and add-on relationships with temporary sorted indexes. A failed refresh keeps the previous catalogue. Resource guards allow 64 MiB of feed plaintext, 256 MiB for a parsed release array and 1 MiB for the authenticated custom document. Older clients still need compatible feeds. The CI loopback test checks refresh, custom entries, duplicate rejection and restart above the former size and count thresholds.

The exFAT image uses 64 KiB clusters with eboot.bin, sce_sys and orbit at its root. The workflow creates a regular image file on the ephemeral Linux runner, checks it with fsck.exfat, then remounts it read-only and compares every file to the ZIP with SHA-256. The image is an alternative app package. Keep the original ZIP installation method if your launcher only supports folders. Hardware testing remains separate.
