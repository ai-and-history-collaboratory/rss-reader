# RSS Reader for Claude

**Bring your newsletters into your research conversations.**

This tool lets Claude read, search, and reference articles from any newsletter or blog you follow — Substack, WordPress, Ghost, or any site with an RSS feed. Instead of switching between tabs or searching your email, you can ask Claude to find and quote from your reading directly inside a conversation.

Built by historians, for historians. Part of the [AI + History Collaboratory](https://github.com/ai-and-history-collaboratory).

---

## What can it do?

Once installed, you can say things like this to Claude:

> *"What has Ethan Mollick written about agents recently?"*

> *"Search my history newsletters for articles about handwriting recognition"*

> *"Show me recent posts from the archive feeds"

> *"Get me the full text of Colin's article about the Ottoman Archive"*

> *"Add Dan Cohen's Humane Ingenuity newsletter at https://buttondown.com/dancohen/rss"*

Claude will search across your configured newsletters, show you results with excerpts, and retrieve full articles — all within the conversation. No copying and pasting from browser tabs.

---

## How does it work?

Most newsletters publish an **RSS feed** — a machine-readable list of their articles. This tool teaches Claude how to fetch and search those feeds on your behalf.

```
Your newsletters ──[RSS feeds]──► This tool ──[MCP protocol]──► Claude
   (on the web)                (on your computer)              (Chat, Cowork, or Code)
```

The tool runs on your own computer. Nothing is sent to any third party. Claude accesses it through Anthropic's **Model Context Protocol (MCP)** — the same system that lets Claude connect to Google Drive, Slack, and other services.

---

## What you need before starting

1. **Claude Desktop** (the application, not the website) with a Pro, Max, Team, or Enterprise subscription
2. **Python 3.10 or later** — if you don't have it, see [Installing Python](#installing-python) below
3. **Windows 10 or 11** (macOS and Linux instructions coming later)

If you're not sure whether you have Python, open the Start menu, type `cmd`, press Enter, and type `python --version`. If you see a version number (like `Python 3.12.1`), you're set.

---

## Installation

### Step 1: Download this repository

Click the green **Code** button at the top of this page, then **Download ZIP**.

Unzip the folder somewhere convenient — your Desktop or Downloads folder is fine.

<!-- SCREENSHOT: GitHub repo page showing the green "Code" button and "Download ZIP" option -->
> 📸 *Screenshot needed: GitHub "Code" button → Download ZIP*

### Step 2: Run the installer

Open the unzipped folder and **double-click `setup.bat`**.

A blue window will appear showing the installation progress. It takes about 1–2 minutes. You'll see checkmarks (✓) as each step completes.

<!-- SCREENSHOT: The setup.bat window showing installation progress with checkmarks -->
> 📸 *Screenshot needed: setup.bat running, showing the blue installer window with progress messages*

When it says **"DONE! You can close this window"**, the installation is complete.

The installer creates a folder at `C:\Users\YourName\mcp-servers\rss-reader\` containing the tool and all its dependencies.

### Step 3: Connect to Claude Desktop

This is the only step that requires editing a text file. The installer will show you exactly what to add, and also saves it to a file you can copy from.

1. Open Claude Desktop
2. Click the **≡** menu (top-left) → **Settings** → **Developer** → **Edit Config**
3. This opens a file called `claude_desktop_config.json`
4. Find the `"mcpServers"` section (or create one) and add the snippet the installer showed you

It will look something like this:

```json
{
  "mcpServers": {
    "rss-reader": {
      "command": "C:\\Users\\YourName\\mcp-servers\\rss-reader\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\YourName\\mcp-servers\\rss-reader\\rss_reader_mcp.py"]
    }
  }
}
```

<!-- SCREENSHOT: Claude Desktop Settings → Developer → Edit Config showing the menu path -->
> 📸 *Screenshot needed: Claude Desktop settings showing how to navigate to config file*

<!-- SCREENSHOT: The claude_desktop_config.json file with the rss-reader entry added -->
> 📸 *Screenshot needed: The config file open in Notepad with the rss-reader section highlighted*

5. Save the file and **restart Claude Desktop**

### Step 4: Verify it works

Open a new Claude conversation and type:

> *"What RSS feeds do you have access to?"*

Claude should list ten pre-configured feeds — five newsletters and five archive/library blogs. If it does, the installation is complete.

<!-- SCREENSHOT: Claude Chat showing the response to "What RSS feeds do you have access to?" with the list of feeds -->
> 📸 *Screenshot needed: Claude listing the configured feeds in a conversation*

---

## Using it in Claude Chat, Cowork, and Code

The RSS Reader works in all three tabs of Claude Desktop:

| Tab | How it works | Best for |
|-----|-------------|----------|
| **Chat** | Ask Claude to search or read articles in conversation | Quick lookups, finding references |
| **Cowork** | Claude can incorporate newsletter content into larger tasks | Research reports, literature reviews |
| **Code** | Available via MCP tools in the terminal | Automated workflows, scripting |

You don't need to do anything different in each tab — Claude automatically has access to the RSS tools in all of them.

<!-- SCREENSHOT: Split view or comparison showing the RSS tools available in Chat and Cowork tabs -->
> 📸 *Screenshot needed: RSS tools appearing in Claude Desktop (tools list or a conversation in Cowork)*

---

## Pre-configured feeds

The tool comes with ten feeds already set up — five AI/productivity newsletters and five institutional feeds from archives and libraries:

**AI & Productivity**

| Newsletter | Author | Focus |
|-----------|--------|-------|
| [Generative Lives](https://generativelives.substack.com) | Colin Greenstreet | AI for historical and archival research |
| [Generative History](https://generativehistory.substack.com) | Mark Humphries | Generative AI in historical teaching and research |
| [One Useful Thing](https://www.oneusefulthing.org) | Ethan Mollick | AI for work, education, and life |
| [Latent Space](https://www.latent.space) | Swyx & Alessio | AI engineering and infrastructure |
| [Forte Labs](https://fortelabs.com) | Tiago Forte | Productivity and knowledge management |

**Archives & Libraries**

| Feed | Institution | Focus |
|------|-----------|-------|
| [The National Archives Blog](https://www.nationalarchives.gov.uk/blogs/) | The National Archives (UK) | Document releases, research guides, collection highlights |
| [Pieces of History](https://prologue.blogs.archives.gov/) | U.S. National Archives (NARA) | Stories behind documents and collections |
| [Library of Congress - Bibliomania](https://blogs.loc.gov/bibliomania/) | Library of Congress | Rare books, special collections, and treasures |
| [Internet Archive Blog](https://blog.archive.org/) | Internet Archive | Open access, digitisation, digital preservation |
| [Arquivos DGLAB](https://arquivos.dglab.gov.pt/noticias/) | DGLAB Portugal | Torre do Tombo, district archives, Information Science (Portuguese) |

**Optional feeds you might want to add:**

These are not pre-configured but work well with the RSS Reader. Add them by asking Claude (e.g., *"Add the Smithsonian history feed"*):

| Feed | URL | Focus |
|------|-----|-------|
| NARA - The Unwritten Record | `https://unwritten-record.blogs.archives.gov/feed/` | Photographs, films, maps, sound recordings |
| National Library of Scotland | `https://blog.nls.uk/feed/` | Digitisation, manuscripts, maps, Scottish history |
| Smithsonian Magazine - History | `https://www.smithsonianmag.com/rss/history/` | Public history journalism |
| British Museum Blog | `https://blog.britishmuseum.org/feed/` | Object-focused posts, global collections |
| National Security Archive | `https://nsarchive.gwu.edu/feed` | Declassified documents, FOIA, Cold War, intelligence |
| LOC - In Custodia Legis | `https://blogs.loc.gov/law/feed/` | Legal history, international law, legislative research |
| LOC - Folklife Today | `https://blogs.loc.gov/folklife/feed/` | Oral history, ethnography, cultural traditions |

---

## Adding your own newsletters

### Option A: Ask Claude (easiest)

Just tell Claude in a conversation:

> *"Add Dan Cohen's Humane Ingenuity newsletter. It's at https://buttondown.com/dancohen/rss"*

Claude will validate the feed, detect the platform, and save it. No restart needed.

### Option B: Edit feeds.json (more control)

Open `C:\Users\YourName\mcp-servers\rss-reader\feeds.json` in any text editor and add an entry. See the [Configuration Guide](RSS_Reader_MCP_Deployment_Memo_v2_0_27022026.md) for details.

### Finding a newsletter's RSS feed

Most platforms publish feeds at predictable URLs:

| Platform | Feed URL pattern |
|----------|-----------------|
| Substack | `https://name.substack.com/feed` |
| WordPress | `https://site.com/feed/` |
| Ghost | `https://site.com/rss/` |
| Buttondown | `https://buttondown.com/author/rss` |
| Medium | `https://medium.com/feed/@author` |

If you can't find the feed, ask Claude: *"Can you help me find the RSS feed for [newsletter name]?"*

---

## Searching with tags

Each feed can have **tags** — labels that let you search groups of feeds at once. The pre-configured feeds use tags like `history`, `ai-tools`, `productivity`, `archives`, `libraries`, and `digital-infrastructure`.

Try:

> *"What have the history writers published this month?"*

> *"Search the archive feeds for new document releases"*

> *"What has the Internet Archive been writing about?"*

> *"Search the productivity feeds for articles about note-taking"*

Claude will figure out which feeds match your request using the tags.

---

## Frequently asked questions

### Is my data sent anywhere?

No. The tool runs entirely on your computer. RSS feeds are fetched directly from the newsletter's website to your machine. Nothing passes through any third-party server.

### Does it work with paywalled newsletters?

RSS feeds only contain what's publicly available. For paid newsletters, you'll see article titles and sometimes a preview, but not the full text of subscriber-only posts.

### What if a newsletter doesn't have an RSS feed?

Most newsletters do, but some platforms (notably LinkedIn newsletters) don't provide RSS feeds. If you can't find one, this tool won't be able to access that source.

### Can I break anything?

No. The tool is entirely read-only — it fetches articles but never posts, edits, or deletes anything. The worst that can happen is an error message if a feed URL is wrong.

### How do I update to a newer version?

Download the new ZIP from this repository and run `setup.bat` again. It will update the server files while preserving your `feeds.json` (your personal feed list).

---

## Installing Python

If you don't have Python installed:

1. Go to [python.org/downloads](https://www.python.org/downloads/)
2. Click the big yellow **"Download Python 3.x.x"** button
3. Run the installer
4. **Important:** On the very first screen, check the box that says **"Add Python to PATH"**
5. Click "Install Now"

<!-- SCREENSHOT: Python installer with "Add Python to PATH" checkbox highlighted -->
> 📸 *Screenshot needed: Python installer showing the "Add python.exe to PATH" checkbox*

After installation, you may need to close and reopen any terminal windows for Python to be recognised.

---

## Troubleshooting

| Problem | What to do |
|---------|-----------|
| `setup.bat` says "Python is not installed" | Install Python (see above) and make sure "Add to PATH" was checked |
| Claude doesn't show RSS tools | Check that `claude_desktop_config.json` is saved correctly, then restart Claude Desktop |
| "Unknown feed" errors | Type *"What RSS feeds do you have?"* to see available feed names |
| A feed shows no articles | The feed URL may be wrong. Try opening it in a browser — you should see XML |
| Claude says "tool not available" | Make sure you're using Claude Desktop (the app), not claude.ai in a browser |

---

## For developers

If you want to inspect or modify the code:

- `rss_reader_mcp.py` — the MCP server (Python, ~500 lines)
- `feeds.json` — feed configuration
- `setup.bat` — Windows installer script
- `requirements.txt` — Python dependencies

The server uses [FastMCP](https://github.com/modelcontextprotocol/python-sdk) (Python MCP SDK) and communicates with Claude via stdio transport. See the [Deployment Memo](RSS_Reader_MCP_Deployment_Memo_v2_0_27022026.md) for architecture details.

Contributions welcome — especially for macOS/Linux install scripts and additional platform parsers.

---

## Credits

Created by [Colin Greenstreet](https://generativelives.substack.com) as part of the *Opening the Ottoman Archive* initiative and the AI + History Collaboratory.

Built with Claude (Anthropic) using the Model Context Protocol.

---

## Licence

MIT — use freely, modify freely, share freely.
