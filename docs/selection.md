# Check a choice before acting on it

An assistant asked for "the cheapest room with at least 2 seats" often stops at the words of the request. It picks the cheapest match, even when the guest's profile shows that it will not suit them. `check_selection` makes those unstated differences visible before anything is chosen.

It is a separate, read-only server with one tool. It uses no model, has no rules about any product or industry, and never suggests a record the caller did not name.

## Setup

Set `MICROMANAGER_RECORDS` to a folder of JSON, JSONL, CSV or TSV files and start the server with `--selections`. Files outside that folder are refused.

```json
{
  "mcpServers": {
    "micromanager-selection": {
      "command": "micromanager",
      "args": ["--selections"],
      "env": { "MICROMANAGER_RECORDS": "/path/to/records" }
    }
  }
}
```

This is in the development build. It is not part of a published release yet.

## What the caller sends

| Input | Meaning |
| --- | --- |
| `files` | Files with the source records |
| `need` | One thing being chosen |
| `requirements` | Field, comparison, value, and the exact words that state or imply it |
| `candidates` | IDs of every plausible record |
| `minimize` | Optional field to keep low, such as `price` |
| `profile_file`, `request` | Who the choice is for, and what they asked |
| `no_preference` | Fields that truly do not matter, and why |

## What comes back

- **Pass, fail or unknown** for each candidate, with the value from its record. A missing fact is unknown, never a pass.
- **Unsettled fields.** These are differences between the passing options that no requirement covers. Profile facts about the same thing appear next to them.
- **The lowest option**, only once everything is settled.
- **`ready`**. Do not act while it is false.

A field the profile contradicts, such as a Twin bed for someone who prefers Queen or King, needs a requirement and cannot be waved through. For other fields, "the request does not say" is accepted only when the reason also considers the profile.

## Limits

- It shows that a decision is missing. The caller still makes it, and can make it badly.
- Records and profiles are linked by field names. If the names have nothing in common, the whole profile is shown and the caller must draw the connection.
- Free text such as names and descriptions is not compared. A difference found only there will not be raised.
- Each record needs a field named `id`, or exactly one field ending in `_id`. Other rows are reported as unknown.
