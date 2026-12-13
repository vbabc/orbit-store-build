# Custom catalogue

Open **App settings → Custom catalogue** in Orbit’s paired browser. **Add release** accepts a download option with a title ID, exact filename and size in bytes. You can enter the fields yourself or use **Read page metadata** to fill in the title, cover and description from a public HTTPS page. Review the suggestions before saving. For a page that requires sign-in or JavaScript, fill in the fields manually. Saved entries are available in Browse on the PS5 and in the browser.

The editor can export or import the same JSON document. Imports replace the custom entries after confirmation. Orbit allows up to 32 custom entries. Multiple options with the same PS5 or PS4 title ID appear together under the custom title. Keep each release ID unique and stable when editing an existing option.

```json
{
  "schemaVersion": 1,
  "entries": [
    {
      "id": "personal-example-base",
      "title": "My test package",
      "titleId": "PPSA00001",
      "url": "https://files.example.org/PPSA00001.pkg",
      "filename": "PPSA00001.pkg",
      "sizeBytes": 1048576,
      "format": "FPKG",
      "sourceId": "personal",
      "pageUrl": "https://example.org/my-test-package",
      "cover": "https://example.org/my-test-package.jpg",
      "description": "My own test package",
      "version": "01.00"
    }
  ]
}
```

`sourceId` is `personal` for a direct HTTPS download. For a supported host’s permanent file page, use `vikingfile`, `archive`, `akirabox`, `datanodes`, or `1fichier` as appropriate. Orbit checks provider URLs and uses its existing download settings. The TorBox indicators show current availability for the configured account and host. An individual link can still fail because of its size, the remaining daily limit, or an upstream rejection.

`pageUrl`, `cover`, `description`, `version`, and `sha256` are optional. An archive also needs `compression` (`zip`, `7z` or `rar`) and `extractedBytes` for a known format. For an archive with unknown contents use `format` = `Unknown` and `archiveContents` = `unverified`.

## Inspect the full feed locally

From the build checkout in WSL, export the sealed feed to readable JSON. The source checkout needs Python, a C compiler and the OpenSSL development files, which are also used by the catalogue generator.

```bash
python3 ci/export-catalogue.py \
  ../orbit-store-1.9.7-source/orbit-store-1.9.7 \
  ../.catalogue-refresh/catalogue-v8-test-r109.enc \
  ../catalogue-v8-r109.json
```

Open the JSON in VS Code and search by title, title ID or release ID. For a change to the shared feed, update the reviewed `catalogue/refresh.json` overlay and use `ci/make-catalogue.sh` with a higher revision. For a personal change, use the editor or its small JSON format above.
