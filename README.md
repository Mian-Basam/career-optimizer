# LinkedIn and Resume Optimizer

By **Mian Basam Ahmad**

Improve your LinkedIn profile or resume with the AI model of your choice.

### ▶ [Use it online](https://mian-basam.github.io/career-optimizer/): nothing to install

Or download it and run it on your own computer (see [Quick start](#quick-start)).

- **14 ready-made prompts:** 7 for LinkedIn and 7 for resumes, written to avoid made-up numbers and achievements
- **Works with any AI provider:** OpenAI, Anthropic, Gemini, OpenRouter and others, or free offline models with Ollama or LM Studio
- **Every prompt can be edited:** change, add, reorder or reset them in the app
- **Private:** your text and API key go only to the provider you pick. There's no account and no server in between

---

## Contents

- [Two ways to use it](#two-ways-to-use-it)
- [Quick start](#quick-start)
- [Choose an AI provider](#choose-an-ai-provider)
- [Optimize your profile or resume](#optimize-your-profile-or-resume)
- [What each prompt does](#what-each-prompt-does)
- [Save and export results](#save-and-export-results)
- [Settings](#settings)
- [Edit the prompts](#edit-the-prompts)
- [Privacy](#privacy)
- [Troubleshooting](#troubleshooting)
- [For developers](#for-developers)

---

## Two ways to use it

| | Website | On your computer |
|---|---|---|
| How to start | Open [mian-basam.github.io/career-optimizer/](https://mian-basam.github.io/career-optimizer/) | Download, then run `start.sh` or `start.bat` |
| Needs | A modern browser (Chrome, Edge, Firefox or Safari) | Python 3.8 or newer |
| Where your text goes | Straight from your browser to the provider you pick | From your computer to the provider you pick |
| Saved prompts | In your browser | In `prompts.user.json` next to the app |
| Ollama / LM Studio | Works, after allowing the website (see [Troubleshooting](#troubleshooting)) | Works with no extra setup |
| Fully offline | No | Yes, with Ollama or LM Studio |

Both versions have the same features. The website is the same `index.html`: when it's opened without `server.py`, it does the server's work in the browser.

---

## Quick start

**Online:** open **[mian-basam.github.io/career-optimizer/](https://mian-basam.github.io/career-optimizer/)** and go to [Choose an AI provider](#choose-an-ai-provider).

**On your computer:** you need **Python 3.8 or newer**. Check with `python3 --version`. If you don't have it, get it from [python.org](https://www.python.org/downloads/). On Windows, tick **Add Python to PATH** when you install it.

| System | How to start |
|---|---|
| Windows | Double-click `start.bat` |
| Mac / Linux | Run `./start.sh` in a terminal, or `python3 server.py` |

Your browser opens at **http://127.0.0.1:8765**. Keep the terminal window open while you use the app, and press **Ctrl+C** in it to stop.

If port 8765 is already used by another program, the app uses the next free port (8766, 8767 and so on) and prints the address in the terminal.

**Command-line options**

```
python3 server.py --port 9000      # start on a different port
python3 server.py --no-browser     # don't open the browser automatically
```

---

## Choose an AI provider

1. Open the **Model and API keys** tab.
2. Pick a provider and paste your API key.
3. Press **Load models**, choose a model, then press **Test connection**.

| Provider | API key | Notes |
|---|---|---|
| OpenAI, Anthropic, Google Gemini, Groq, Mistral, DeepSeek, xAI, Together, Perplexity | Yes | Get a key from the provider's website |
| OpenRouter | Yes | One key gives access to hundreds of models from many companies |
| Ollama | No | Free and offline. Install [Ollama](https://ollama.com), then run `ollama pull llama3.1` (or another model) |
| LM Studio | No | Free and offline. Start its local server from inside LM Studio |
| Custom | Optional | Any OpenAI-compatible address, such as vLLM, LiteLLM or a company gateway |

**Keys from environment variables.** Instead of pasting a key, you can set it before you start the app. The app then shows "found in …", and you can leave the key box empty.

```
export OPENAI_API_KEY=sk-...        # Mac / Linux
set OPENAI_API_KEY=sk-...           # Windows
```

The supported names are `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `MISTRAL_API_KEY`, `DEEPSEEK_API_KEY`, `XAI_API_KEY`, `TOGETHER_API_KEY` and `PERPLEXITY_API_KEY`.

---

## Optimize your profile or resume

1. Choose the **LinkedIn profile** or **Resume** tab.
2. **Fill in your context:** target role, years of experience, industry, top strengths, real numbers you can back up, and tone. Both tabs share this, and the browser remembers it.
3. **On the Resume tab, paste the job description.** Leave it empty for a general resume.
4. **Add your current profile or resume.** Paste the text, or press **Upload a file** (.docx, .pdf or .txt).
5. **Tick what to improve** and press **Optimize**.

Results appear as they're written, one section per prompt. By default, 3 prompts run at once.

**Other options**

| Option | What it does |
|---|---|
| **Review and edit prompt before sending** | Shows the full text of each prompt so you can change it before it's sent |
| **Use earlier results in later prompts** | Gives each prompt the results of the ones before it, so rewrites can build on the audit. Prompts then run one at a time, which is slower |
| **Copy prompt** | Copies the filled-in prompt so you can paste it into ChatGPT, Claude.ai or any other chat app instead |
| **Stop** | Cancels the run. Finished sections are kept |

> **Tip:** The prompts never make up numbers. Where a figure is missing, the result shows a placeholder such as `[X%]`. Replace these with your real figures before you use the text.

---

## What each prompt does

**LinkedIn profile**

| Prompt | Result |
|---|---|
| Full profile audit | Scores, top fixes and rewrites for every section |
| Keyword optimization | Recruiter search keywords you're missing, worked into your profile |
| Headline | 5 options under 220 characters |
| Unique value proposition | 5 opening hooks for your About section |
| About section | A 200–260 word rewrite that reads well on a phone |
| Experience section | Bullets for every role that lead with results |
| 30-second pitch | A short spoken intro for networking and interviews |

**Resume**

| Prompt | Result |
|---|---|
| Resume audit and ATS match | Match score, missing keywords and risks for automated resume screening (ATS) |
| Tailor to this job | A full tailored resume plus a list of what changed |
| Professional summary | 3 versions, 50–70 words each |
| Rewrite experience bullets | Before-and-after bullets in the format "did X, measured by Y, by doing Z" |
| Skills section for ATS | Skills grouped and spelled the way the job description spells them, plus gaps |
| Condense to 1–2 pages | A tighter resume plus a list of what was cut |
| Final proofread | Errors, tense, formatting and missing contact details |

---

## Save and export results

| Button | Result |
|---|---|
| **Copy** (top) | Copies all sections |
| **Copy** (on a section) | Copies that section only |
| **.md** | Downloads a Markdown file |
| **Word** | Downloads a .docx file with headings, bullets and tables |
| **PDF** | Opens the print dialog. Choose **Save as PDF** |
| **Compare with original** | Shows your original text next to the results |
| **Past results** | Reopens one of your last 10 runs. They're stored in this browser only |

---

## Settings

All of these are in **Model and API keys**.

| Setting | Default | Notes |
|---|---|---|
| Temperature | Provider default | Lower is more consistent, higher is more creative. Leave it blank if unsure |
| Max output tokens | 4096 | The longest reply allowed. If a section ends with **[Cut off: …]**, raise this and run it again |
| Prompts to run at once | 3 | 1 to 4. Use 1 for local models on a slow computer, or if the provider reports a rate limit |
| Remember API keys on this computer | On | Turn off to keep keys only until you close the tab |

---

## Edit the prompts

Open the **Edit prompts** tab to:

- Change any prompt's title, description and text
- Add, delete or reorder prompts
- Change the **context template**, the text placed before every prompt
- Change the **system prompt** and the **rules** added to every prompt (under *General*)
- Reset one prompt, or everything, to the defaults

**Placeholders** you can use in any prompt or in the context template:

| Placeholder | Filled with |
|---|---|
| `{{role}}` | Target role |
| `{{years}}` | Years of experience |
| `{{industry}}` | Target industry or companies |
| `{{strengths}}` | Top 3 strengths |
| `{{proof}}` | Proof points |
| `{{tone}}` | Tone |
| `{{jd}}` | Job description (Resume tab) |
| `{{source}}` | Your current profile or resume |

Your edits are saved in `prompts.user.json`. The original `prompts.json` is never changed, so a reset always works. You can also edit either file in a text editor and reload the page.

---

## Privacy

- **Website:** there is no server in between. The page is plain files on GitHub Pages, and your browser talks straight to the provider you pick.
- **On your computer:** the app accepts connections only from your own computer. Other devices on your network can't reach it.
- Your profile, resume and API keys go only to the provider you choose. With **Ollama** or **LM Studio**, nothing leaves your computer.
- API keys are kept in your browser's storage, or only until the tab closes if you turn off **Remember API keys on this computer**.
- Your context, past results, settings and edited prompts (on the website) are stored in this browser only. Clear them with **Past results → Clear past results**, or by clearing the site data in your browser.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| The browser shows "404 Not Found", or the page doesn't load | Another program may be on the port. Check the terminal for the address the app actually used, or start it with `--port 9000` |
| "The local server is not running" | You opened `index.html` directly. Start the app with `start.sh`, `start.bat` or `python3 server.py` instead |
| `Address already in use` / all ports in use | Close the other program, or use `--port` with a different number |
| "Add your … API key" | Paste a key in **Model and API keys**, or set the environment variable before starting |
| "Could not reach http://localhost:11434" | Ollama isn't running. Start it, then press **Load models** |
| Ollama doesn't work **on the website** | Ollama must allow the website. Quit Ollama, then start it with `OLLAMA_ORIGINS=https://mian-basam.github.io ollama serve` (Mac/Linux), or set `OLLAMA_ORIGINS` in your Windows environment variables and restart Ollama. Use Chrome, Edge or Firefox, because Safari blocks this |
| LM Studio doesn't work **on the website** | In LM Studio's server settings, turn on **Enable CORS** |
| "model not found" | Press **Load models** and pick a model from the list |
| A section ends with **[Cut off: …]** | Raise **Max output tokens** and run that prompt again |
| A rate-limit error | Set **Prompts to run at once** to 1 |
| A PDF won't upload | The PDF reader loads from the internet the first time. Offline with the local app, run `python3 -m pip install pypdf` and restart. Scanned PDFs have no text to read, so paste the text instead |
| A `.doc` file won't upload | Open it in Word and save it as `.docx` |
| `python3` / `python` not found | Install Python 3 from [python.org](https://www.python.org/downloads/) |

---

## For developers

**Files**

```
server.py           local server (Python standard library only)
index.html          the whole app: HTML, CSS and JavaScript in one file
prompts.json        default prompts (keep unchanged so resets work)
prompts.user.json   your edited prompts (created when you save)
start.sh/.bat       launchers
tests/              automated tests
```

**How it works.** At start-up, `index.html` checks for `server.py` by requesting `/api/providers`.

- **Server found (local app):** AI requests go through `server.py`, prompts are saved to `prompts.user.json`, and PDF reading can fall back to `pypdf` when offline.
- **No server (website):** the page calls the provider's API directly with `fetch`. It sends Anthropic's `anthropic-dangerous-direct-browser-access` header, loads the default prompts from `prompts.json`, and saves edits to `localStorage`.

In both modes, the browser reads Word files and builds Word downloads itself, using a small built-in ZIP reader and writer, and reads PDFs with [pdf.js](https://mozilla.github.io/pdf.js/) loaded from jsDelivr. OpenAI-compatible providers use `/chat/completions`, and Anthropic uses `/messages`. Replies are streamed.

**Publishing.** GitHub Pages serves the `main` branch from the repository root. Any push to `main` updates the website within a minute or two.

**Local server API** (used by the local app only)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/providers` | The list of providers |
| GET / POST / DELETE | `/api/prompts` | Read, save or reset the prompts |
| POST | `/api/models` | List the models a provider offers |
| POST | `/api/chat` | Send one prompt and stream the reply. Errors include `fatal: true` when they would affect every prompt (key, model, address) |
| POST | `/api/extract` | Turn an uploaded .docx, .pdf or .txt file into text |
| POST | `/api/export/docx` | Build a Word file from the result sections |

**Run the tests**

```
python3 -m unittest discover tests
```

The tests cover reading the providers' streamed replies, cut-off detection, which errors stop a run, Word export and upload, and the port fallback. They run against a fake provider, so no API key or internet connection is needed.

---

## License

[MIT](LICENSE) © 2026 Mian Basam Ahmad. You're free to use, change and share this app, as long as you keep the copyright notice.
