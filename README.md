# Orbit Store build

This independent build applies the Phase 1–2 changes to the checksum-pinned [Orbit Store 1.9.7 source bundle](https://github.com/saawant12/orbit-store-ps5/releases/tag/v1.9.7). The patch removes the global 11.60 package warning, keeps title-specific firmware guidance, and adds an adjustable download format order with FPKG first by default.

The [Build Orbit Store workflow](.github/workflows/build.yml) runs on pushes to `main` and supports manual runs from the Actions tab. It tests the browser, native app, backend download policy and bundled catalogue, builds both PS5 binaries, and verifies the contents of the TV package.

The build applies the reviewed [catalogue overlay](catalogue/refresh.json) on top of Orbit's bundled revision 107. The overlay records the source snapshots and provider metadata for new file options. It uses Orbit's original catalogue compiler and format. The catalogue build identifies itself as service 1.9.8 and TV app 1.13.8 so it can take precedence over the previous bundled service.

A successful run attaches one public build artifact with the PS5 service ELF, TV app FFPKG, unpackable app ZIP, catalogue feed, checksums, package verification report, and corresponding source bundle. The source bundle contains the patched application source and the pinned dependency sources and notices. These are independent CI builds for evaluation. Consult the bundled `THIRD-PARTY-NOTICES.md` and upstream [build notes](https://github.com/saawant12/orbit-store-ps5/releases/tag/v1.9.7) before redistributing them.
