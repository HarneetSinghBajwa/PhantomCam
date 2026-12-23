# Maintainer release checklist

## Routine change

1. Create a small branch from main. Update code, tests and user instructions in the same pull request. Require review of changes to camera, dependencies, Windows setup, CI and networking.
2. The read-only Windows source workflow runs on pull requests and pushes to main. Protect main with the **verify** status check and restrict release creation to maintainers. A manual workflow dispatch on main can also rehearse installer creation. It does not publish, tag, or upload an installer.
3. Update `BUILD` in [app/__init__.py](../app/__init__.py) and the changelog. Use a fresh version for changed bits. Tags must be `v` plus the exact version. Stable numeric Windows builds use fourth field 65535. `-beta.N` uses 1 through 65534. Beta 2 sorts before beta 10 and both sort before stable.

## Candidate and evidence

Build once following [BUILD.md](BUILD.md) from a reviewed clean commit on an isolated Windows machine. Retain the same installer bytes through testing and release. Store private installer and test data outside public workflow artifacts. Compare the inventory against the lock, model manifest, native dependency origins and license evidence. Inspect embedded resources and dynamic imports. Collect all required third-party corresponding source, notices, build instructions and modifications into `.build/release/PhantomCam-<version>-third-party-source.tar.gz`. A list of links alone is insufficient for this review.

Complete [the validation matrix](VALIDATION.md), including independent clean installations, real meetings, upgrade and rollback. Keep original evidence private. Only mark a gate complete after review. Record a local `.build/review.json` with the exact `version`, full `commit`, the SHA-256 of each of the three files keyed by its filename, and a true value for every item in `CHECKS` in [stage_release.py](../tools/stage_release.py). Do not commit it. The tool cannot prove a human test was performed.

```powershell
.build/venv/Scripts/python.exe -B tools/stage_release.py .build/review.json
```

The script refuses a dirty checkout, changed artifacts and missing checks. It creates a new local `.build/reviewed-<version>` folder with the reviewed installer, inventory, application source archive, third-party source archive, build details and checksums. Check the packaged source from a separate account, build it and compare behavior. Verify the hashes again before upload. Preserve all sources for the duration required by the applicable licenses.

## Publish only after approval

Create a GitHub **draft** on the exact reviewed commit and tag. Set prerelease for betas. Attach only the six files staged above. Inspect every asset and source archive. Obtain explicit release authorization and publish the draft. Confirm ordinary users can download all files and verify checksums. Never silently substitute a different build.

Use this first line and a short user-facing second line to enable the app's notification for a compatible installer.

```text
Available for Windows 11 x64
Describe the most important change in one sentence.
```

State whether the build is unsigned, the expected installer filename and digest, supported OS, known limitations, camera setup, update and rollback instructions, privacy and corresponding source. Link the inventory and notices. Revisit Windows publisher signing before stable.

The notifier reads up to 50 entries from the [GitHub release list](https://docs.github.com/en/rest/releases/releases#list-releases). It checks the marker, channel, tag, uploaded file state and fixed release URL. Stable installations ignore betas. Startup checks are normally limited to once per day. Manual checks are separate and respect rate limits. Notices are deferred until the panel is visible and the webcam stopped. **Later** dismisses the offer for this session. **Download on GitHub** rechecks eligibility before opening the release page. There is no background installer execution.

## Upgrade, repair and rollback

Quit PhantomCam from its tray menu first. Setup uses a stable application ID and installs each version under `%LOCALAPPDATA%\Programs\PhantomCam\versions`. It checks local runtime imports and assets before shortcut creation. A previous installation is retained under its own version number. Existing settings are copied to `before-<new-version>.json` under the application directory when the backup does not already exist. A future settings schema is treated as read-only.

If a new version fails, quit it. Keep a copy of the current preferences. Restore the corresponding backup to `%LOCALAPPDATA%\PhantomCam\settings.json` and launch the previous executable directly from its version folder. To restore its shortcuts, run the previously verified installer. Start with the webcam off, confirm settings, redo the empty room and test privately. Uninstall through Windows Installed apps. Preferences are kept unless explicitly erased. OBS Studio is independent. Never remove the user's other camera software as part of recovery.

To withdraw an update, replace the first release-note line with a clear warning and recovery instructions, verify the update is no longer offered, and publish a corrected version only after retesting. Do not reuse a tag.
