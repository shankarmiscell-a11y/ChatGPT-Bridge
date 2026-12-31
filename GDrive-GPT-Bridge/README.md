# GDrive-GPT-Bridge — Codex plugin

A Codex plugin that synchronizes an **authorised, project-scoped conversation inventory** into readable PDFs and commits incremental changes to the configured Git repository.

## What the plugin does

1. Identifies the active ChatGPT Project and its exact display name from available context or an authorised inventory.
2. Includes the current conversation only when its stable ID and complete message history are available.
3. Includes sibling conversations only when an authorised source explicitly identifies them as belonging to the same Project.
4. Creates the project-named archive folder automatically.
5. Generates one PDF per conversation, maintains a manifest, and writes a timestamped sync report.
6. Runs a dry run before changes, preserves unrelated files, and commits only to branch `Bridge`.

The plugin does not implement a private ChatGPT Project API or infer missing conversation membership. It uses the packaged Python script and the Git/GitHub capabilities available in the Codex environment.

## Important source limitation

A normal ChatGPT data export may contain conversations without a reliable Project-membership field. When invoked in a project conversation, the plugin should include the current conversation if its stable ID and complete message history are available in context, and include sibling conversations only from an authorised project-scoped source. Supply a project-scoped JSON inventory using the schema below. If project membership or conversation history cannot be established, stop and request an authorised inventory rather than exporting unrelated or fabricated chats.

## Repository target and privacy

- Repository: `https://github.com/shankarmiscell-a11y/ChatGPT-Bridge`
- Branch: `Bridge` (never silently use `main`)
- Archive root: `GDrive-GPT-Bridge/`

**Privacy warning:** the configured GitHub repository is public. Any conversation PDF, manifest metadata, or report committed there is publicly readable. Obtain explicit user confirmation before the first sync. Do not place confidential conversations in this public repository.

## Input format

Create a UTF-8 JSON file with this shape:

```json
{
  "project": {
    "id": "project-stable-id",
    "title": "Project title"
  },
  "source": {
    "type": "chatgpt-export-or-authorised-connector",
    "complete": true
  },
  "conversations": [
    {
      "id": "conversation-stable-id",
      "title": "Conversation title",
      "updated_at": "2026-12-31T12:00:00Z",
      "messages": [
        {
          "id": "message-stable-id",
          "role": "user",
          "created_at": "2026-12-31T11:55:00Z",
          "content": "Message text"
        },
        {
          "id": "message-stable-id-2",
          "role": "assistant",
          "created_at": "2026-12-31T11:56:00Z",
          "content": "Assistant response"
        }
      ]
    }
  ]
}
```

Set `source.complete` to true only when the source guarantees a complete inventory for that exact project. Use false for partial exports or uncertain coverage. Each conversation must have a stable ID and an ordered messages array. Message content can be plain text or a list of text/content parts; unsupported attachment payloads are labelled, not silently treated as archived media.

## Install from the repository marketplace

In Codex CLI:

```bash
codex plugin marketplace add shankarmiscell-a11y/ChatGPT-Bridge@Bridge
codex plugin marketplace list
```

Then open the Plugins browser (`/plugins` in CLI), select **ChatGPT Bridge Plugins**, and install **GDrive GPT Bridge**. In the ChatGPT desktop app, add the same repository marketplace through the Plugins Directory and install the plugin. Restart Codex if the skill does not appear.

## Run the packaged synchronizer

Requirements: Python 3.10+, Git, and access to the target repository.

```bash
python -m pip install -r GDrive-GPT-Bridge/requirements.txt
git clone https://github.com/shankarmiscell-a11y/ChatGPT-Bridge.git
cd ChatGPT-Bridge
git switch Bridge
python GDrive-GPT-Bridge/scripts/sync.py --input /path/to/project-inventory.json --repo . --dry-run
```

Review the proposed changes, confirm the project and conversation list, and obtain explicit approval before uploading conversation content to the public repository. Then run:

```bash
python GDrive-GPT-Bridge/scripts/sync.py --input /path/to/project-inventory.json --repo .
```

Deletion reconciliation is disabled by default. It requires both a complete source inventory and explicit approval:

```bash
python GDrive-GPT-Bridge/scripts/sync.py --input /path/to/project-inventory.json --repo . --confirm-deletions
```

The script checks the branch and working tree, writes PDFs, updates the manifest and report, then commits the batch. It never force-pushes and does not push automatically; use the normal authenticated Git remote workflow after reviewing the commit.

## Project-specific archive layout

```text
ChatGPT-Bridge/
└── GDrive-GPT-Bridge/
    └── <sanitized-project-name>/
        ├── chats/
        │   └── <sanitized-conversation-title>--<conversation-id>.pdf
        ├── manifest.json
        └── reports/
            └── sync-report-<UTC-timestamp>.md
```

Different Projects are kept in separate folders. A project folder is created automatically when the first sync for that Project runs.

## Status meanings

- NEW — conversation ID not previously archived in this project folder
- UPDATED — content or metadata changed; PDF regenerated
- RENAMED — title/path changed while content stayed the same
- UNCHANGED — content and title unchanged; PDF untouched
- DELETED — removed only after complete inventory and explicit approval
- ERROR — item could not be processed

The manifest and report are committed with the PDFs. A report records whether deletion reconciliation was performed or skipped.
