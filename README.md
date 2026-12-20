# Wiki PDF

A Frappe app that adds to the [Frappe Wiki](https://github.com/frappe/wiki):

- a **Download PDF** button that downloads the whole wiki as one PDF, in English and 21 Indian languages;
- **page tools** for the wiki: a site-wide style, "Page X of N", sidebar section numbers and image layout;
- **Audio Topics**: public pages where visitors can play audio and, if allowed, download it.

It works with Frappe 15 and 16, and with both Wiki 2 and Wiki 3.

## Features

### Translated PDF

- One PDF of the whole wiki space, with a cover, a table of contents, page numbers and section numbers (1, 1.1, 1.2…).
- English plus 21 languages: Kannada, Tamil, Hindi, Telugu, Marathi, Bengali, Gujarati, Malayalam, Urdu, Punjabi, Odia, Assamese, Sanskrit, Konkani, Dogri, Maithili, Meitei, Nepali, Santali, Sindhi and Tulu.
- Rendered with WeasyPrint. Noto fonts for every script are bundled with the app, so text shapes correctly and survives redeploys.
- **Builds run in the background.** Saving a page only marks the PDFs as outdated. A build runs when someone downloads an outdated PDF, when an admin clicks **Rebuild**, or every Friday at 6 am.
- **Translations are cached per page and language**, so only changed pages are translated again.
- **Wiki PDF Build** (Desk) shows each language's status, progress and last error, with **Rebuild This Language** and **Rebuild All Languages** buttons.
- **The PDF is public**, so it only ever includes the site's public files. Private images and other server files are left out.

### Wiki page tools

- **Wiki Style Settings:** font, paragraph and heading alignment, heading and link colours (light and dark mode), and custom CSS. These apply to every wiki page and to the PDF.
- **"Page X of N"** next to "Last updated".
- **Number sidebar sections** (Wiki 3): shows 1, 1.1, 1.2… in the sidebar.
- **Image settings** in the editor: align, wrap text beside the image, and set its width.
- Fixes for Wiki 3 showing older markdown as raw text, and for Wiki 2's Edit menu and pages being overwritten.

### Audio Topics

- **Audio Topic:** a topic with several audio files, published at `/audio/<topic>`.
- **Published** controls whether the page is visible. **Allow Download** controls whether each file has a Download button.
- Audio is stored as private files and streamed through a server check, which supports seeking. Unpublished topics return 404 to guests.
- Upload several files at once. Each file's title and length are shown in Desk and on the page.
- **Audio Settings:** choose which formats can be uploaded (MP3, M4A, MP4 sound only, AAC, WAV, OGG, OGA, Opus, FLAC, WebM).

## Installation

```sh
cd frappe-bench
bench get-app https://github.com/Azim-Premji-Foundation-Social-Sector/wiki-one-click-pdf.git
bench --site <site> install-app wiki_pdf
bench build --app wiki_pdf
bench restart
```

The `wiki` app must be installed on the site. WeasyPrint needs Pango on the server (on Debian or Ubuntu: `apt install libpango-1.0-0 libpangoft2-1.0-0`).

## Configuration

### Translation service

Set these in the site config with `bench --site <site> set-config <key> <value>`:

| Key | Meaning |
|---|---|
| `wiki_pdf_translation_provider` | `google` (default), `gemini`, `claude`, `groq` or `deepseek` |
| `google_translate_api_key` | Google Cloud Translation API key |
| `gemini_api_key`, `gemini_model` | Gemini key and an optional model |
| `anthropic_api_key`, `claude_model` | Claude key and an optional model |
| `groq_api_key`, `groq_model` | Groq key and an optional model |
| `deepseek_api_key`, `deepseek_model` | DeepSeek key, or an OpenRouter key (`sk-or-...`), and an optional model. The default model is `deepseek/deepseek-chat` (OpenRouter) or `deepseek-chat`. |
| `wiki_pdf_translation_concurrency` | How many batches are translated at once (default 4). Lower it if you get HTTP 429 errors. |
| `wiki_pdf_space` | The Wiki Space to build the PDF from. By default, the first published space with content is used. |

Never commit API keys. Keep them in the site config only.

### Settings in Desk

- **Wiki Style Settings:** the wiki's look, and **Sidebar → Number sidebar sections**.
- **Wiki PDF Build:** status and rebuilds for each language.
- **Audio Settings:** allowed audio formats.

Who can open and edit these comes from the standard Frappe role permissions. By default, System Manager has full access, and Website Manager can manage Audio Topics.

## Deploying an update

```sh
bench --site <site> migrate
bench build --app wiki_pdf
bench restart
bench --site <site> clear-cache
bench --site <site> clear-website-cache
```

Built JS bundles are committed in `wiki_pdf/public/dist`, but always run `bench build` after an update. When a release changes how the PDF looks, every language's PDF rebuilds once, using the cached translations. See the [release notes](spec/README.md) for each release's steps.

## Development

```sh
# tests
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --module wiki_pdf.tests.test_pdf_security
bench --site <site> run-tests --module wiki_pdf.wiki_pdf.doctype.audio_topic.test_audio_topic

# lint (CI runs the same checks)
ruff check .
semgrep scan --config <frappe/semgrep-rules>/rules --severity ERROR .
```

CI (`.github/workflows/ci.yml`) runs on every pull request. It runs ruff and Frappe's semgrep rules, then the tests on Frappe 15 and Frappe 16.

Docs and release notes live in [`spec/`](spec/README.md).

## License

MIT
