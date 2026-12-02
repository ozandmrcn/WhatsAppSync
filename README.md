# WhatsAppSync

Turn exported WhatsApp chat backups into a fast, self-contained, browsable web archive.

WhatsAppSync reads WhatsApp chat exports (a folder or a `.zip`) from `newdata/`, parses the
`.txt` transcript, copies the attached media, merges everything with what was already synced,
and generates a static HTML site in `synceddata/` — chat list, chat pages, media galleries,
global search, dark/light theme and deep links. It is a single Python script that uses **only
the standard library**, so there is nothing to install and nothing to run in the background.

> **Not an API client.** This project never talks to WhatsApp. It only works on files you have
> already exported from the app (Chat → More → Export chat → Include media).

---

## Table of contents

- [Features](#features)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Repository layout](#repository-layout)
- [Input format](#input-format)
- [Output layout](#output-layout)
- [How a sync run works](#how-a-sync-run-works)
- [Message types](#message-types)
- [Chat slugs and URLs](#chat-slugs-and-urls)
- [Search, pagination and deep links](#search-pagination-and-deep-links)
- [Web interface](#web-interface)
- [Privacy and safety](#privacy-and-safety)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)

---

## Features

| Feature | What it does |
| --- | --- |
| **Zero dependencies** | Runs on Python 3 with the standard library only. |
| **Folder or ZIP input** | Accepts one folder per chat, or a `.zip` per chat, dropped into `newdata/`. |
| **Incremental sync** | New exports are merged with previously synced messages; duplicates are removed by `(timestamp, sender, first 80 chars)`. |
| **Merge-safe** | Chats that disappear from `newdata/` are still served from `synceddata/json/`, so the archive never silently loses history. |
| **Media handling** | Images, video, audio/voice notes, stickers and documents are copied next to the generated pages and rendered inline. |
| **Global search** | Client-side search across every chat, results grouped per conversation with links to the matching message. |
| **Pagination** | Chats larger than 3,000 messages are split by day boundaries, newest page first. |
| **Media gallery + lightbox** | Grid overview of all media, fullscreen viewer with arrow navigation, thumbnail strip and "go to message". |
| **Dark / light theme** | Follows the OS preference on first visit, then remembers the choice in `localStorage`. |
| **Deep links** | Link straight to a page or a single message: `?page=2`, `?page=2&msg=msg-2-15`. |
| **Safe re-runs** | The previous `index.html` is saved to `synceddata/backups/` before each run (last 5 kept). |
| **Responsive** | Desktop-first layout that also works on phone-sized screens. |

---

## Requirements

- **Python 3.7 or newer.**
- No `pip install`, no virtualenv, no database, no Node.js.
- A modern browser to view the generated archive.

---

## Quick start

```bash
git clone https://github.com/ozandmrcn/WhatsAppSync.git
cd WhatsAppSync

# 1. Put your exports into newdata/
#    newdata/My Chat/  -> chat .txt + media files
#    or newdata/My Chat.zip

# 2. Generate the archive
python sync.py

# 3. Open the result
#    synceddata/index.html
```

On Windows you can simply double-click `sync.py` if `.py` files are associated with Python, or
run `python sync.py` from PowerShell in the project folder.

The console output reports how many chats were found, which ones were updated, how many
messages were merged, and where the output was written:

```
WhatsApp verileri taraniyor...
  newdata icinde 3 sohbet bulundu.
  synceddata icinde 2 mevcut sohbet.
  Isleniyor: Family
    -> Guncelleme: mevcut sohbet birlestiriliyor
    -> JSONdan 1240 mesaj yuklendi
    -> Birlestirilmis: 1310 mesaj
  ...

===== TAMAMLANDI =====
Sohbet sayisi: 3
  Family: 1310 mesaj, 184 medya
Cikti: ...\synceddata
```

(Literal console messages are ASCII-only and chat names fall back to a lossy encoding when the
terminal cannot print them, so a run never crashes on a Windows code page.)

---

## Repository layout

```
WhatsAppSync/
├── sync.py          # the entire tool: parser, merger, HTML/CSS/JS generator
├── newdata/         # input: your WhatsApp exports (git-ignored, keeps only .gitkeep)
├── synceddata/      # output: generated archive (git-ignored)
├── README.md
└── .gitignore
```

---

## Input format

Every direct child of `newdata/` is treated as one conversation:

```
newdata/
├── Family/
│   ├── Family ile WhatsApp Sohbeti.txt
│   ├── IMG-20240110-WA0001.jpg
│   ├── VID-20240110-WA0002.mp4
│   └── ...
└── Work.zip           # same files, zipped
```

Rules the parser applies:

1. **Chat folder:** any sub-folder containing at least one `.txt` file is a chat. If several
   `.txt` files exist, the one whose name matches the folder is preferred, otherwise the largest.
2. **ZIP:** extracted to a temporary directory. Both layouts are understood — the archive
   containing a single chat folder, or the files sitting at the ZIP root (the ZIP name is then
   used as the chat name).
3. **Media:** files with a known extension in the same folder as the transcript are copied.
   Media referenced in the transcript but missing on disk still keeps its message text.
4. **Transcript:** one message per line, continuation lines are appended to the previous message.

The expected transcript shape is the **Turkish WhatsApp export format**:

```
10.01.2024 14:32 - Ozan: Hello there
10.01.2024 14:33 - Ayşe: IMG-20240110-WA0001.jpg (dosya ekli)
10.01.2024 14:34 - Messages and calls are end-to-end encrypted.
```

- Timestamp: `DD.MM.YYYY HH:MM` (24-hour, no seconds).
- `Sender: message` lines are regular messages; lines with only a timestamp are system messages.
- The attachment marker `(dosya ekli)` is understood; file names are also detected by the
  `IMG-`/`VID-`/`AUD-`/`STK-`/`DOC-` pattern anywhere in the line.
- Encoding is auto-detected in the order `utf-8-sig`, `utf-8`, `latin-1`, with a
  replacement-character fallback.

---

## Output layout

```
synceddata/
├── index.html              # landing page with one tile per chat
├── search_index.json       # machine-readable global search index
├── backups/
│   └── index_YYYYmmdd_HHMMSS.html
├── html/
│   └── {slug}.html         # one self-contained page per chat
├── json/
│   └── {slug}.json         # parsed messages + media map (sync source of truth)
└── media/
    └── {Chat Name}/        # copied attachments
```

The HTML pages are static: CSS and JavaScript are inlined, so the folder can be opened from
disk (`file://`), copied to a USB stick, or served by any static web server. The only external
requests are the media files that live in the same folder tree.

---

## How a sync run works

1. **Backup** — existing `synceddata/index.html` is copied to `synceddata/backups/`
   (timestamped, at most 5 files kept).
2. **Discover** — `newdata/` is scanned for chat folders and ZIP exports.
3. **Parse** — each transcript becomes a list of messages with `date`, `date_str`, `sender`,
   `content` and `type`.
4. **Copy media** — attachments are copied to `synceddata/media/{Chat Name}/`; files already
   present with the same size are skipped.
5. **Merge** — for a chat that already exists, messages from `json/{slug}.json` are loaded
   (falling back to reverse-parsing the old HTML pages), merged with the new ones, de-duplicated
   on `(date_str, sender, content[:80])` and sorted chronologically.
6. **Preserve** — chats that exist only in `synceddata/` are reloaded from JSON and re-rendered,
   never dropped.
7. **Render** — every chat page, the shared search index and `index.html` are written.
8. **Report** — message and media counts per chat are printed.

Because step 5 keeps the JSON copy, repeated syncs of overlapping exports converge instead of
duplicating history.

---

## Message types

| Type | Detected by | Rendered as |
| --- | --- | --- |
| `text` | default | plain bubble with preserved line breaks |
| `image` | `IMG-*`, `.jpg`, `.jpeg`, `.png`, `.gif` | inline image, clickable for fullscreen |
| `video` | `VID-*`, `.mp4`, `.mov`, `.avi`, `.mkv`, `.3gp` | inline player with generated thumbnail |
| `audio` | `AUD-*`, `.m4a`, `.mp3`, `.ogg`, `.opus`, `.wav`, `.aac` | compact audio player |
| `sticker` | `STK-*`, `.webp` | small centered image |
| `document` | `DOC-*`, `.pdf`, `.docx`, `.xlsx`, `.pptx`, `.vcf`, `.csv`, … | download/open link with icon |
| `empty` | empty content | faded "view-once / deleted media" placeholder |
| `system` | timestamp-only line | centered italic notice |

Messages sent by the archive owner are right-aligned and green; everyone else is left-aligned
and white.

---

## Chat slugs and URLs

Chat names become file names through a deterministic slug function:

1. Unicode NFKD normalization.
2. Non-word characters replaced with `_`, runs of whitespace collapsed.
3. Emoji are preserved when the name contains them.
4. Names that are not plain ASCII (or start with a non-alphanumeric character) get a 4-character
   MD5 suffix; otherwise empty results fall back to `chat_<hash>`.
5. Slugs that start with a digit are prefixed with `c_`.
6. Result is truncated to 80 characters.

| Chat name | Slug |
| --- | --- |
| `Ahmet ile WhatsApp Sohbeti` | `Ahmet_ile_WhatsApp_Sohbeti` |
| `Hüseyin ile WhatsApp Sohbeti` | `Hu_seyin_ile_WhatsApp_Sohbeti_e5a1` |
| `🌚 ile WhatsApp Sohbeti` | `🌚_ile_WhatsApp_Sohbeti_e806` |

Pages live at `synceddata/html/{slug}.html` and are linked from `index.html`.

---

## Search, pagination and deep links

- **Global search** runs against `window._chatIndex`, which is embedded in every chat page, and
  groups hits per chat with date, sender and a snippet. Clicking a hit navigates to the right
  chat, page and message.
- **Pagination** triggers above `PAGE_SIZE = 3000` messages. Pages break on day boundaries and
  are ordered newest-first; a pager bar under the message list shows `Page X / Y` and page
  buttons.
- **Deep links** use the page and message ids baked into the DOM:
  - `html/{slug}.html?page=3`
  - `html/{slug}.html?page=3&msg=msg-3-42`

  The target message is scrolled into view and briefly highlighted.

---

## Web interface

- **Landing page** — one card per chat with a link into the conversation.
- **Chat page** — sticky date dividers, sender labels, timestamp on every bubble, back link and
  theme toggle in the header.
- **Lightbox** — click any image/video/sticker/audio: fullscreen view, prev/next arrows,
  keyboard support (`←`, `→`, `Esc`), a scrollable thumbnail strip, and **"Mesaja git"** to jump
  back to the exact bubble.
- **Media gallery** — the floating button in the bottom-right opens a responsive grid of all
  media in the chat; clicking an item opens it in the lightbox.
- **Theme** — WhatsApp-like light palette and a dark palette; the choice persists.

---

## Privacy and safety

The generated archive contains the **entire readable history and all media** of the chats you
feed in. Treat `synceddata/` as sensitive as the phone it came from.

- `.gitignore` excludes `newdata/` (except `.gitkeep`), `synceddata/` and `*.zip`, so raw
  exports and generated output are not committed by accident.
- Nothing is uploaded anywhere by this tool; there is no network code in `sync.py`.
- Sharing `synceddata/` means sharing the conversations. Strip `json/` and `media/` if you only
  need the pages for people who already have the media.

---

## Known limitations

- **Turkish export format only.** The date pattern (`DD.MM.YYYY HH:MM`), the attachment marker
  `(dosya ekli)` and system-message handling assume a phone set to Turkish. Exports in other
  locales parse dates as `None` and fall back to raw text.
- **The owner is hard-coded** as `Ozan`; only that sender is drawn as "sent". Change the
  comparison in `render_message` to match your own display name in exports.
- **UI strings are Turkish** ("Ara", "Medya", "Sayfa", …). This is baked into the generated
  HTML templates in `sync.py`.
- **One-way rendering.** HTML pages are output; editing them by hand is overwritten on the next
  run.
- **ZIP extraction is temporary.** Extracted folders are not deleted explicitly after a run, so
  the OS temp directory can grow; clear it occasionally.
- **No scheduling or watching.** Re-run `python sync.py` whenever you add a new export.
- **Large archives are heavy.** Everything is embedded per page (search index included), so a
  chat with tens of thousands of messages produces multi-megabyte HTML files.
- **No license file** is included in this repository yet.

---

## Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `0 sohbet bulundu` | `newdata/` is empty, or each chat is nested one level too deep. Chats must be direct children of `newdata/`. |
| Chat appears but has no media | Media files were not in the export, or the export was "without media". Re-export with media included. |
| Dates show as raw text | The transcript uses a non-Turkish date format. |
| Messages on the wrong side | The sender name does not match the hard-coded owner (`Ozan`). |
| Broken images | `synceddata/media/` was moved, renamed, or served from a different root than `synceddata/html/`. Keep the output folder intact. |
| Unexpected crash | The traceback is written to `__pycache__/last_error.log` and the exception message is printed. |
| Stale page after a big merge | Old browsers cache aggressively — hard refresh (`Ctrl+F5`). |

---

## Contributing

Issues and pull requests are welcome. Keep changes dependency-free (standard library only) and
preserve the single-file design unless there is a strong reason to split it.
