# GDrive-GPT-Bridge — Codex plugin

A Codex plugin that synchronizes an **authorised, project-scoped conversation inventory** into readable PDFs and commits incremental changes to the configured Git repository.

## Important source limitation

A normal ChatGPT data export may contain conversations without a reliable Project-membership field. The plugin therefore does **not** guess which conversations belong to a Project. When invoked in a project conversation, it should include the current conversation if its stable ID and complete message history are available in context, and include sibling conversations only from an authorised project-scoped source. Supply a project-scoped JSON inventory using the schema below. If project membership or conversation history cannot be established, stop and request an authorised inventory rather than exporting unrelated or fabricated chats.

## Repository target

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

The source's `complete` flag must be true only when the source guarantees a complete inventory for that exact project. Use false for partial exports or uncertain coverage. Each conversation must have a stable ID and an ordered messages array. Message content can be plain text or a list of text/content parts; unsupported attachment payloads are labelled, not silently treated as archived media.

## Install and run

Requirements: Python 3.10+, Git, and access to the target repository.

To register the repository marketplace in Codex CLI, run:

```bash
codex plugin marketplace add shankarmiscell-a11y/ChatGPT-Bridge@Bridge
codex plugin marketplace list
```

Then open the Plugins browser in Codex (`/plugins` in CLI), select **ChatGPT Bridge Plugins**, and install **GDrive-GPT-Bridge**. For the Codex desktop app, add the same repository marketplace through its Plugins Directory. Restart Codex after installing if the skill does not appear.

```bash
python -m pip install -r requirements.txt
git clone https://github.com/shankarmiscell-a11y/ChatGPT-Bridge.git
cd ChatGPT-Bridge
git switch Bridge
python GDrive-GPT-Bridge/scripts/sync.py --input /path/to/project-inventory.json --repo .
```

Review the proposed changes first:

```bash
python GDrive-GPT-Bridge/scripts/sync.py --input /path/to/project-inventory.json --repo . --dry-run
```

Deletion reconciliation is disabled by default. It requires both a complete source inventory and explicit approval:

```bash
python GDrive-GPT-Bridge/scripts/sync.py --input /path/to/project-inventory.json --repo . --confirm-deletions
```

The script checks the branch and working tree, writes PDFs, updates the manifest and report, then commits the batch. It never force-pushes. It does not push automatically; use the normal authenticated Git remote workflow after reviewing the commit.

## Archive layout

```text
GDrive-GPT-Bridge/
├── chats/<sanitized-title>--<conversation-id>.pdf
├── manifest.json
└── reports/sync-report-<UTC-timestamp>.md
```

## Status meanings

- NEW — conversation ID not previously archived
- UPDATED — content or metadata changed; PDF regenerated
- RENAMED — title/path changed while content stayed the same
- UNCHANGED — content and title unchanged; PDF untouched
- DELETED — removed only after complete inventory and explicit approval
- ERROR — item could not be processed

The manifest and report are committed with the PDFs. A report records whether deletion reconciliation was performed or skipped.
