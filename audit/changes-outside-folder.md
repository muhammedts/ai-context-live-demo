# Changes outside live-demo\

Each entry is a change made on this laptop outside `live-demo\`, with what, where, when and who approved it. Nothing in the parent event folder (decks, notes) is changed; `tests\parent_hashes.ps1 -Mode verify` checks that against `audit\baseline.txt`.

## 1. Ollama and its model store

- **When:** 2026-12-12 (step 0)
- **Approved by:** the owner ("ok you can download the model and do everything"); PLAN.md "Setup scope"
- **What:** Ollama 0.40.21, installed with `winget install --id Ollama.Ollama -e` (winget verified the installer hash)

| Where | What is there |
|-------|---------------|
| `%LOCALAPPDATA%\Programs\Ollama\` | Ollama program files (3.36 GB) |
| `%USERPROFILE%\.ollama\models\` | Model store: qwen3.5:4b and qwen3.5:9b (9.20 GB) |
| `%USERPROFILE%\.ollama\id_ed25519` | Key pair Ollama creates on first start |
| `%LOCALAPPDATA%\Ollama\` | Ollama app data and logs |
| User Startup folder | `Ollama.lnk` (the tray app starts at sign-in) |
| User PATH | Ollama install folder |
| HKCU uninstall list | "Ollama version 0.40.21" |

- **How to remove:** Settings > Apps > Ollama > Uninstall. Then delete `%USERPROFILE%\.ollama\` to free the model space.
- **Details:** `audit\step-0-build.md`.

## 2. Git for Windows

- **When:** 2026-12-13
- **Approved by:** the owner, on the decision card "Install Git on your laptop so passed steps can be pushed to GitHub?". They chose "Install Git, I sign in once".
- **What:** Git for Windows 2.56.1.2. Command: `winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements --silent --disable-interactivity`. winget verified the installer hash, and the installer ran as administrator (machine-wide).

| Where | What is there |
|-------|---------------|
| `C:\Program Files\Git\` | Git program files. Includes Git Credential Manager 3.1.0, whose system config sets `credential.helper=manager`. |
| System PATH | `C:\Program Files\Git\cmd` (the installer default) |
| HKLM uninstall list | "Git" |

- **Not changed:** no global git config (`%USERPROFILE%\.gitconfig`) was written. The name and email are set only in `live-demo\.git\config`.
- **GitHub sign-in:** stored by Git Credential Manager in Windows Credential Manager, entry `git:https://github.com`. The owner signs in in the browser, and I never see or store a token.
- **How to remove:** Settings > Apps > Git > Uninstall. To forget the sign-in, remove `git:https://github.com` in Control Panel > Credential Manager > Windows Credentials.

## 13 December 2026: parent folder

- Tarek saved `Modern_Data_Platforms_v8_Mixed.pptx` in PowerPoint at 11:26:16 (his own change).
  New baseline `audit\baseline-2026-12-13.txt`.
- `.claude\launch.json` in the parent folder was created at 13:41 by Tarek's own design tool and
  later removed. Not created by this build.
