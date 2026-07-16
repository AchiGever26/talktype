# Publishing TalkType on GitHub — step by step

This is your personal cheat-sheet for putting TalkType on GitHub and shipping releases.

## One-time setup

1. **Create a GitHub account** at github.com if you don't have one.

2. **Install the GitHub CLI** (easiest way):
   ```powershell
   winget install GitHub.cli
   gh auth login          # follow the prompts, choose HTTPS + browser login
   ```

3. **Create the repository and push** (run inside the talktype folder):
   ```powershell
   gh repo create talktype --public --source . --description "Free, open-source voice dictation for Windows" --push
   ```
   That's it — your code is now at `https://github.com/<your-username>/talktype`.

4. **Fix the placeholder links**: search the repo for `OWNER` (README.md, CONTRIBUTING.md,
   pyproject.toml, packaging/installer.iss) and replace with your GitHub username, then:
   ```powershell
   git add -A
   git commit -m "Point links at real repo"
   git push
   ```

## Shipping a release (every time)

Releases are fully automated by `.github/workflows/release.yml`. You just push a tag:

```powershell
git tag v0.1.0
git push origin v0.1.0
```

GitHub Actions then (takes ~10-15 minutes):
1. Builds the app with PyInstaller on a clean Windows machine
2. Builds `TalkType-Setup-0.1.0.exe` with Inno Setup
3. Zips a portable version
4. Computes SHA256 checksums
5. Publishes everything as a GitHub Release with auto-generated notes

Watch progress under the **Actions** tab of your repo. When it's done, the download
link for users is `https://github.com/<your-username>/talktype/releases/latest`.

For the next release: bump `__version__` in `src/talktype/__init__.py` and
`packaging/version_info.txt`, commit, then tag `v0.2.0` and push the tag.

## Making it discoverable

- Add topics to the repo (gear icon on the repo page): `dictation`, `speech-to-text`,
  `whisper`, `windows`, `voice-typing`, `hebrew`, `parakeet`
- Record a short GIF of dictation in action and put it at the top of the README
  ([ScreenToGif](https://www.screentogif.com/) is free)
- Once stable, submit to **winget** so users can `winget install talktype`
  (https://github.com/microsoft/winget-pkgs — there's a wizard: `wingetcreate new`)

## Submitting to winget (free, one-time ~20 min)

Winget accepts unsigned installers (verified by hash), so this works before code signing.

1. `winget install Microsoft.WingetCreate`
2. `wingetcreate new https://github.com/AchiGever26/talktype/releases/download/v0.1.0/TalkType-Setup-0.1.0.exe`
3. Prompts: identifier `AchiGever26.TalkType`, version `0.1.0`, publisher `AchiGever26`,
   name `TalkType`, license `MIT`, moniker `talktype`, short description.
4. Say yes to submit — it authorizes GitHub in the browser and opens a PR to
   `microsoft/winget-pkgs`. Sign the CLA when the bot comments. Merge takes ~1-3 days.
5. Users can then run: `winget install talktype`

Each future release: 
`wingetcreate update AchiGever26.TalkType --version X.Y.Z --urls <installer URL> --submit`

## Code signing via SignPath Foundation (free for OSS)

Removes the SmartScreen "unknown publisher" warning. TalkType meets their criteria
(OSI license, released, documented, maintained, no proprietary code).

1. Apply at https://signpath.io/solutions/open-source-community ("Apply now"):
   project URL, MIT license, description, your maintainer role.
2. Review takes days to a couple of weeks.
3. On approval you get an org + project slug + API token. Notes:
   - The Windows "Publisher" will read **SignPath Foundation** (they hold the cert).
   - Their terms require the download page to say binaries are signed by SignPath
     Foundation (one line in the README).
4. Then: add the SignPath GitHub Action to `release.yml` (submit unsigned installer →
   signed exe comes back → attach to release) and put the API token in the repo's
   Actions secrets (Settings → Secrets and variables → Actions).

Interim alternative if ever needed: Azure Trusted Signing (~$10/month).
