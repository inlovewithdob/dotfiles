---
name: system-survey
description: Survey the live Linux system and build or update the project context documents system/hardware.md, system/storage.md and system/components.md. Use this whenever the system/ documents are missing (e.g. after a reinstall or on a fresh checkout of this project), when the user asks to (re)build, refresh, regenerate, verify or audit the system docs, or when they ask whether the docs still match the real system — even if they do not name the skill.
---

# System survey

The `system/` documents give agents long-term context about this machine: what hardware it has, how storage is laid out, which components are installed, how they relate and where their configuration lives. They are not stored in chezmoi because they describe the current installation, not the desired one; this skill recreates them from the real system and keeps them honest.

## Two modes

- **Build** — `system/` (or one of the three files) does not exist. Survey the system and write the missing documents. Nothing can be lost, so write them directly and then report what was written.
- **Reconcile** — the documents exist. They contain knowledge the system cannot reveal: decisions and their reasons, measurements, workarounds, history ("`-p` alone does not work in Hyprland", "fan limit ~5050 RPM after maintenance"). Never rebuild over them. Compare each statement with the system, then present the proposed edits and apply them only after the user agrees (the project's CLAUDE.md requires consent for any change to `system/*.md`).

## Workflow

1. Read `AGENTS.md` and `CLAUDE.md` of the project, and the existing `system/*.md` if any.
2. Survey the system with the checklists in `references/checklists.md`. Run read-only commands only. Batch independent commands.
3. Commands that need root: `sudo` asks for a password, so do not run them yourself. Collect them into one short list, show it, and ask the user to run them as `! sudo ...` so the output lands in the session. Continue with what is available; mark what stayed unverified.
4. Build mode: write the documents (see "What goes into the documents"). Reconcile mode: produce the report below, wait for consent, then edit.
5. Report the outcome, including what could not be checked and why.

## What goes into the documents

The documents describe long-term structure and decisions, not a snapshot. Include what stays true until someone deliberately changes the system:

- hardware models, IDs and quirks that matter for configuration;
- disks, partitions, encryption, file systems, subvolumes, mount points, swap, snapshot setup, purpose of the data;
- software components, what they are for, how they connect, which services start them, paths to their configuration (including the chezmoi source path when a file is managed by chezmoi), locally built or pinned packages, custom units and scripts.

Leave out volatile state: current temperatures and fan speeds, PIDs, uptime, load, free space, DHCP leases, package versions (unless a version is pinned or matters for a decision), the list of every installed package.

Never write secrets: passwords, tokens, private keys, Wi-Fi PSKs, VPN keys, contents of `.env`/`auth.json`, NetworkManager connection profiles. Mention that such files exist and that their contents are excluded, as the current documents do.

Keep the established structure: one `##` section per subsystem, short bullet lists, paths in backticks, cross-references between the three documents instead of duplicates. Write in the language of the existing documents; when building from scratch, in the language the user is using.

Distinguish verified facts from inferences. If something could only be inferred (e.g. "hybrid graphics mode not confirmed"), say so in the document rather than stating it as fact.

## Reconcile report

Group by document. For each one list:

- **Confirmed** — briefly, only the count or the sections, not every line.
- **Differs** — the statement in the document, what the system shows, and the proposed edit.
- **New** — components or structure present in the system but missing from the document, with the proposed text.
- **Not found** — statements about things the system no longer has. Propose removal only if the thing is clearly gone; otherwise ask.
- **Not checkable** — statements the system cannot confirm (decisions, measurements, reasons). Keep them unchanged and list them so the user can decide if any are obsolete.

Then ask which edits to apply. Apply exactly those; do not reword unrelated sections.
