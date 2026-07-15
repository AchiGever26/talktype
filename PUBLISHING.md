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

## About the SmartScreen warning

Unsigned .exes show "Windows protected your PC" until the file builds download
reputation. Options, in order of practicality:
1. Live with it — the README explains it; reputation accrues as downloads grow
2. Apply for **free open-source code signing** at [SignPath.io](https://signpath.io/open-source) —
   they sign OSS releases at no cost
3. Azure Trusted Signing (~$10/month) if the project takes off
