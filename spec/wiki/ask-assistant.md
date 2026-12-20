# Ask button (AI assistant)

An **Ask** button on every Wiki 3 page opens a chat panel. Visitors ask questions and an AI agent answers from the wiki's published pages. It uses Flow, which comes with **Frappe 16**. On Frappe 15 the setting can't be turned on.

## How it works

```text
wiki page (guest)
  Ask button  ── shown only if Wiki Style Settings → Ask is on and the agent is fit
    frappe.flow.api.guest.start(agent)        → session + token (kept in the tab)
    frappe.flow.api.guest.send(session, ...)  → run
    frappe.flow.api.guest.entries(...)        → answer, polled every 1.5 s
Flow Agent (Public, only the knowledge search tool)
  Knowledge Base ← Wiki Document, published pages of the space
```

- The button is only added when the agent is **enabled**, **Public**, and has **no tools or sub-agents** except Flow's own read-only knowledge search. Guest chats run tools without approval, so this is checked on the server when settings are saved and again each time the page head is built.
- Each visitor address can send `Guest Messages per Hour` messages (Flow Settings, default 30).
- Answers are shown as plain text. The panel says that answers are written by AI and can be wrong.
- On phones and tablets (below 1024 px wide) the button sits bottom-left, clear of Wiki's Menu button.

## Set it up on a site

Do these in Desk as System Manager, in this order.

1. **Model provider:** Flow → **Flow Provider** → `openrouter` (or the provider you use). Tick **Enabled** and set its API key there. Use a key with a spending limit, and not the same key as the PDF translation.
2. **Chat model:** **Flow Model**, e.g. title `DeepSeek chat`, model ID `openrouter/deepseek/deepseek-chat`, provider `openrouter`.
3. **Embedding model:** a second **Flow Model** with **Embedding model** ticked. Then **Flow Knowledge Settings** → Embedding Model = that model. Flow calls embeddings through LiteLLM; OpenAI (`openai/text-embedding-3-small`) and Gemini (`gemini/text-embedding-004`) providers are the safe choice. An OpenRouter embedding model is not yet tested here: if the knowledge source shows an error after syncing, switch to one of those.
4. **Knowledge base:** **Flow Knowledge Base**, e.g. `Creche guidelines`. Add a **Flow Knowledge Source**:
   - Source Type: `DocType`, Reference DocType: `Wiki Document`;
   - Filters: `{"is_published": 1, "is_group": 0, "wiki_space": "<space name>"}`. Index only spaces that guests can read: the assistant can quote anything in the index;
   - Content Fields: `title, content`; tick **Auto Sync** so edits are re-indexed.
   - Wait until its status is synced and Chunk Count is above 0.
5. **Agent:** **Flow Agent**, e.g. `Wiki Assistant`:
   - Model: the chat model; Knowledge Bases: the one above; tick **Enabled** and **Public**;
   - leave **Tools** and **Sub Agents** empty. Flow adds its knowledge search tool by itself;
   - Instructions, for example: *Answer only from the creche guidelines knowledge base. Name the page each answer comes from. If the guidelines don't cover the question, say so. Keep answers short.*
6. **Turn it on:** **Wiki Style Settings** → **Ask (AI assistant)** → tick **Show an Ask button**, Flow Agent = `Wiki Assistant`, Save.
7. **Check:** open a wiki page in a private window. The Ask button appears bottom-right; ask a question the wiki answers.

To turn it off, untick **Show an Ask button**. Making the agent private or disabled, or adding a tool, also hides the button.

## Cost and data

- Every visitor message is a paid model call on the provider key from step 1. The per-address limit caps one visitor; the key's spending limit caps the total.
- Chats are stored as Flow Sessions. The agent's **Session Retention Days** decides how long.

## Tests

`bench --site <site> run-tests --module wiki_pdf.tests.test_ask_assistant`. On Frappe 15 only the "needs Flow" tests run; CI runs both versions.
