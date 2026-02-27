"""
RSS Reader MCP Server
======================
A read-only MCP server that fetches, caches, and searches articles from
any RSS/Atom feed — Substack, WordPress, Ghost, Medium, or generic.

Version: 2.0
Date: 27 February 2026
Author: Colin Greenstreet (with Claude)

WHAT CHANGED FROM v1.0:
-----------------------
1. Feeds stored in external feeds.json (not hardcoded in Python)
2. Feed management tools: add/remove feeds from inside Claude
3. Multi-feed selection: pick specific feeds per query, or filter by tag
4. Platform detection: auto-detects Substack/WordPress/Ghost/Medium
   and adapts parsing for richer metadata extraction
5. Generalised to ANY RSS/Atom feed, not just Substack

ARCHITECTURE:
------------
  feeds.json ←→ MCP Server ←→ Claude (via stdio)
       ↕              ↕
  [persisted]    [in-memory cache]

  - feeds.json is the source of truth for configured feeds
  - Server loads it at startup and reloads when feeds are added/removed
  - Feed content is cached in memory with configurable TTL
  - All tools are read-only except feed management (add/remove)

LEARNING NOTES:
--------------
  - The @mcp.tool() decorator registers functions as MCP tools
  - Pydantic models define input schemas (Claude sees these as JSON Schema)
  - Optional[List[str]] lets Claude pass zero, one, or many feed names
  - Platform detection uses heuristics on both URL and feed XML content
  - The server is stateless between restarts (cache is in-memory only)
"""

import json
import os
import time
import re
from html import unescape
from pathlib import Path
from typing import Optional
from datetime import datetime

# --- Third-party imports ---
import feedparser
import httpx
from pydantic import BaseModel, Field, ConfigDict
from mcp.server.fastmcp import FastMCP


# =============================================================================
# CONFIGURATION
# =============================================================================

# Path to the feeds configuration file (same directory as this script)
FEEDS_FILE = Path(__file__).parent / "feeds.json"

# Cache settings
CACHE_TTL_SECONDS = 900  # 15 minutes

# HTTP settings
HTTP_TIMEOUT = 30.0
USER_AGENT = "RSSReader-MCP/2.0"


# =============================================================================
# PLATFORM DETECTION
# =============================================================================
# LEARNING NOTE: Different blogging platforms structure their RSS feeds
# differently. By detecting the platform, we can extract richer metadata.
#
# Detection strategy (in priority order):
#   1. Explicit platform in feeds.json (user override)
#   2. URL pattern matching (substack.com, medium.com, etc.)
#   3. Feed XML content (generator tags, namespace declarations)
#
# This is best-effort — we fall back to "generic" gracefully.
# =============================================================================

PLATFORM_URL_PATTERNS = {
    "substack": ["substack.com"],
    "medium": ["medium.com"],
    "ghost": [],  # Ghost uses custom domains, detected via XML
    "wordpress": [],  # WordPress uses custom domains, detected via XML
}

PLATFORM_XML_SIGNATURES = {
    "substack": ["Substack Inc"],
    "wordpress": ["wordpress.org", "WordPress"],
    "ghost": ["Ghost"],
    "medium": ["Medium"],
}


def detect_platform(url: str, feed_xml: str, configured_platform: str = None) -> str:
    """
    Detect the blogging platform for a feed.

    LEARNING NOTE: We check three sources in priority order:
    1. What the user explicitly set in feeds.json
    2. URL patterns (e.g., substack.com in the URL)
    3. Generator/namespace tags in the XML itself

    Returns: 'substack', 'wordpress', 'ghost', 'medium', or 'generic'
    """
    # Priority 1: User-configured platform
    if configured_platform and configured_platform != "auto":
        return configured_platform

    # Priority 2: URL patterns
    url_lower = url.lower()
    for platform, patterns in PLATFORM_URL_PATTERNS.items():
        for pattern in patterns:
            if pattern in url_lower:
                return platform

    # Priority 3: XML content signatures
    xml_lower = feed_xml.lower() if feed_xml else ""
    for platform, signatures in PLATFORM_XML_SIGNATURES.items():
        for sig in signatures:
            if sig.lower() in xml_lower:
                return platform

    return "generic"


def extract_platform_metadata(entry: dict, platform: str) -> dict:
    """
    Extract platform-specific metadata from a feed entry.

    LEARNING NOTE: Each platform includes different bonus metadata
    in its RSS entries. For example:
    - WordPress often includes categories and tags
    - Substack includes subtitle fields
    - Ghost includes feature images
    - Medium includes estimated reading time

    We normalise these into a common 'extras' dictionary.
    """
    extras = {"platform": platform}

    if platform == "wordpress":
        # WordPress includes category tags
        tags = entry.get("tags", [])
        if tags:
            extras["categories"] = [t.get("term", "") for t in tags if t.get("term")]

    elif platform == "substack":
        # Substack sometimes includes subtitle in description
        subtitle = entry.get("subtitle", "")
        if subtitle:
            extras["subtitle"] = subtitle

    elif platform == "ghost":
        # Ghost often includes a feature image
        media = entry.get("media_content", [])
        if media:
            extras["feature_image"] = media[0].get("url", "")

    elif platform == "medium":
        # Medium includes reading time estimate via dc:creator sometimes
        extras["note"] = "Medium feeds may contain truncated content"

    return extras


# =============================================================================
# FEED CONFIGURATION MANAGEMENT
# =============================================================================
# LEARNING NOTE: feeds.json is both human-editable and programmatically
# updatable. The server loads it at startup and rewrites it when feeds
# are added or removed via MCP tools. This dual approach means:
#   - You can hand-edit it in a text editor (initial setup)
#   - Claude can modify it during a conversation (on-the-fly changes)
#   - Changes persist across server restarts
# =============================================================================

def load_feeds_config() -> dict:
    """Load feed configuration from feeds.json."""
    if not FEEDS_FILE.exists():
        return {}
    try:
        with open(FEEDS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("feeds", {})
    except (json.JSONDecodeError, KeyError) as e:
        raise RuntimeError(f"Error reading {FEEDS_FILE}: {e}")


def save_feeds_config(feeds: dict) -> None:
    """Save feed configuration to feeds.json."""
    data = {
        "_comment": "RSS Feed Reader MCP Server — Feed Configuration v2.0",
        "_instructions": "Add feeds here. Each key is a short name for tool calls. Tags let you query groups.",
        "feeds": feeds,
    }
    with open(FEEDS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


# Global feeds dict — loaded at startup, updated by management tools
_feeds_config: dict = {}


def _reload_config():
    """Reload feeds from disk into memory."""
    global _feeds_config
    _feeds_config = load_feeds_config()


# =============================================================================
# FEED FETCHING AND CACHING
# =============================================================================

_feed_cache: dict[str, dict] = {}


async def _fetch_feed(feed_key: str) -> list[dict]:
    """
    Fetch and parse an RSS/Atom feed with caching and platform detection.

    Returns a list of post dictionaries with normalised fields.
    """
    if feed_key not in _feeds_config:
        available = ", ".join(sorted(_feeds_config.keys()))
        raise ValueError(
            f"Unknown feed '{feed_key}'. Available feeds: {available}. "
            f"Use rss_list_feeds to see all, or rss_add_feed to add new ones."
        )

    feed_info = _feeds_config[feed_key]
    now = time.time()

    # Check cache freshness
    if feed_key in _feed_cache:
        cached = _feed_cache[feed_key]
        if now - cached["timestamp"] < CACHE_TTL_SECONDS:
            return cached["posts"]

    # Fetch fresh feed
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                feed_info["url"],
                timeout=HTTP_TIMEOUT,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise RuntimeError(
                f"HTTP {e.response.status_code} fetching '{feed_key}' from {feed_info['url']}. "
                f"Check the URL is correct."
            )
        except httpx.TimeoutException:
            raise RuntimeError(
                f"Timeout fetching '{feed_key}'. URL: {feed_info['url']}"
            )
        except httpx.ConnectError:
            raise RuntimeError(
                f"Connection failed for '{feed_key}'. URL: {feed_info['url']}. "
                f"Check the domain exists and is reachable."
            )

    raw_xml = response.text
    parsed = feedparser.parse(raw_xml)

    if parsed.bozo and not parsed.entries:
        raise RuntimeError(
            f"Failed to parse feed '{feed_key}': {parsed.bozo_exception}"
        )

    # Detect platform
    configured_platform = feed_info.get("platform", "auto")
    platform = detect_platform(feed_info["url"], raw_xml, configured_platform)

    # Update config with detected platform if it was auto
    if configured_platform == "auto" or not configured_platform:
        _feeds_config[feed_key]["platform"] = platform

    posts = []
    for entry in parsed.entries:
        # Extract full content — different feeds structure this differently
        content_html = ""
        if hasattr(entry, "content") and entry.content:
            # Atom-style content (Substack, Ghost)
            content_html = entry.content[0].get("value", "")
        if not content_html:
            # RSS-style content:encoded (WordPress)
            content_html = entry.get("content", [{}])
            if isinstance(content_html, list):
                content_html = content_html[0].get("value", "") if content_html else ""
        if not content_html:
            content_html = entry.get("summary", "")

        # Plain text versions
        summary_text = _strip_html(entry.get("summary", content_html))[:500]
        content_text = _strip_html(content_html)

        # Platform-specific extras
        extras = extract_platform_metadata(entry, platform)

        posts.append({
            "title": entry.get("title", "Untitled"),
            "link": entry.get("link", ""),
            "published": entry.get("published", "Unknown date"),
            "published_parsed": entry.get("published_parsed"),
            "summary": summary_text,
            "content_html": content_html,
            "content_text": content_text,
            "author": entry.get("author", feed_info.get("author", "Unknown")),
            "feed_key": feed_key,
            "feed_title": feed_info.get("title", feed_key),
            "extras": extras,
        })

    # Sort by date, newest first
    posts.sort(
        key=lambda p: p.get("published_parsed") or time.gmtime(0),
        reverse=True,
    )

    # Update cache
    _feed_cache[feed_key] = {"posts": posts, "timestamp": now}

    return posts


def _strip_html(html_text: str) -> str:
    """Remove HTML tags and decode entities to plain text."""
    if not html_text:
        return ""
    text = re.sub(r"<[^>]+>", " ", html_text)
    text = unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _resolve_feed_keys(
    feeds: Optional[list[str]] = None,
    tags: Optional[list[str]] = None,
) -> list[str]:
    """
    Resolve which feeds to query based on explicit names and/or tags.

    LEARNING NOTE: This is the multi-feed selection logic.
    - If both feeds and tags are None → return ALL feeds
    - If feeds is specified → use those exact feed keys
    - If tags is specified → find all feeds matching ANY of those tags
    - If both → union of explicit feeds + tag-matched feeds
    """
    result = set()

    if feeds:
        for f in feeds:
            if f in _feeds_config:
                result.add(f)
            else:
                pass  # Silently skip unknown feeds; error shown in results

    if tags:
        tags_lower = {t.lower() for t in tags}
        for key, info in _feeds_config.items():
            feed_tags = {t.lower() for t in info.get("tags", [])}
            if tags_lower & feed_tags:  # Set intersection — any tag matches
                result.add(key)

    if not feeds and not tags:
        result = set(_feeds_config.keys())

    return sorted(result)


def _extract_excerpt(text: str, query: str, context_chars: int = 200) -> str:
    """Extract a text excerpt around the first occurrence of search terms."""
    if not text:
        return ""
    text_lower = text.lower()
    query_lower = query.lower()

    idx = text_lower.find(query_lower)
    if idx == -1:
        for word in query_lower.split():
            idx = text_lower.find(word)
            if idx != -1:
                break

    if idx == -1:
        return text[:context_chars]

    start = max(0, idx - context_chars // 2)
    end = min(len(text), idx + len(query) + context_chars // 2)
    return text[start:end].strip()


# =============================================================================
# MCP SERVER
# =============================================================================

mcp = FastMCP("rss_reader_mcp")


# =============================================================================
# TOOL: LIST FEEDS (discovery)
# =============================================================================

@mcp.tool(
    name="rss_list_feeds",
    annotations={
        "title": "List Configured RSS Feeds",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def rss_list_feeds() -> str:
    """List all configured RSS feeds with their tags and metadata.

    Use this first to discover what feeds are available, their short names
    (for use in other tools), and their tags (for filtering).

    Returns:
        str: Markdown-formatted list of all configured feeds
    """
    _reload_config()

    if not _feeds_config:
        return (
            "No feeds configured. Use `rss_add_feed` to add one, "
            "or edit feeds.json directly."
        )

    # Collect all tags for summary
    all_tags = set()
    for info in _feeds_config.values():
        all_tags.update(info.get("tags", []))

    lines = [f"## Configured RSS Feeds ({len(_feeds_config)} sources)\n"]

    if all_tags:
        lines.append(f"**Available tags:** {', '.join(sorted(all_tags))}\n")

    for key in sorted(_feeds_config.keys()):
        info = _feeds_config[key]
        tags_str = ", ".join(info.get("tags", [])) or "none"
        platform = info.get("platform", "auto")
        lines.append(f"### {info.get('title', key)} (`{key}`)")
        lines.append(
            f"**Author:** {info.get('author', '?')} | "
            f"**Platform:** {platform} | "
            f"**Tags:** {tags_str}"
        )
        lines.append(f"{info.get('description', '')}")
        lines.append(f"Feed URL: `{info['url']}`\n")

    return "\n".join(lines)


# =============================================================================
# TOOL: ADD FEED
# =============================================================================

class AddFeedInput(BaseModel):
    """Input for adding a new RSS feed."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    key: str = Field(
        ...,
        description=(
            "Short name for this feed (used in other tool calls). "
            "Lowercase, no spaces. E.g., 'fortelabs', 'latentspace'"
        ),
        min_length=1,
        max_length=50,
        pattern=r"^[a-z0-9_-]+$",
    )
    url: str = Field(
        ...,
        description="Full URL of the RSS/Atom feed. E.g., 'https://example.com/feed'",
        min_length=10,
    )
    title: str = Field(
        ...,
        description="Human-readable name. E.g., 'Forte Labs'",
    )
    author: str = Field(
        default="Unknown",
        description="Author name. E.g., 'Tiago Forte'",
    )
    description: str = Field(
        default="",
        description="Brief description of the feed's focus",
    )
    tags: list[str] = Field(
        default_factory=list,
        description=(
            "Tags for grouping and filtering. "
            "E.g., ['ai-tools', 'productivity']. Lowercase recommended."
        ),
        max_length=10,
    )
    platform: str = Field(
        default="auto",
        description=(
            "Platform hint: 'substack', 'wordpress', 'ghost', 'medium', "
            "'generic', or 'auto' to detect automatically"
        ),
    )


@mcp.tool(
    name="rss_add_feed",
    annotations={
        "title": "Add an RSS Feed",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def rss_add_feed(params: AddFeedInput) -> str:
    """Add a new RSS/Atom feed to the configuration.

    The feed is saved to feeds.json and immediately available for
    listing, reading, and searching. Works with any RSS or Atom feed:
    Substack, WordPress, Ghost, Medium, or any other platform.

    Args:
        params (AddFeedInput): Feed details including key, URL, title, and tags

    Returns:
        str: Confirmation message with detected platform
    """
    _reload_config()

    if params.key in _feeds_config:
        return (
            f"Feed '{params.key}' already exists "
            f"('{_feeds_config[params.key].get('title', '?')}'). "
            f"Use rss_remove_feed first if you want to replace it."
        )

    # Test the feed URL
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                params.url,
                timeout=HTTP_TIMEOUT,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            )
            response.raise_for_status()
            raw_xml = response.text
    except Exception as e:
        return f"Error: Could not fetch feed at {params.url} — {e}"

    # Parse to verify it's valid RSS/Atom
    parsed = feedparser.parse(raw_xml)
    if parsed.bozo and not parsed.entries:
        return (
            f"Error: URL returned content but it doesn't appear to be a "
            f"valid RSS/Atom feed. Parser error: {parsed.bozo_exception}"
        )

    # Detect platform
    platform = detect_platform(params.url, raw_xml, params.platform)

    # Save to config
    _feeds_config[params.key] = {
        "url": params.url,
        "title": params.title,
        "author": params.author,
        "description": params.description,
        "tags": [t.lower() for t in params.tags],
        "platform": platform,
    }
    save_feeds_config(_feeds_config)

    return (
        f"✓ Added feed '{params.key}' ({params.title})\n"
        f"  Platform detected: {platform}\n"
        f"  Articles found: {len(parsed.entries)}\n"
        f"  Tags: {', '.join(params.tags) or 'none'}\n\n"
        f"You can now use `rss_list_posts`, `rss_get_post`, or "
        f"`rss_search_posts` with feed='{params.key}'."
    )


# =============================================================================
# TOOL: REMOVE FEED
# =============================================================================

class RemoveFeedInput(BaseModel):
    """Input for removing an RSS feed."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    key: str = Field(
        ...,
        description="Short name of the feed to remove. Use rss_list_feeds to see available names.",
        min_length=1,
    )


@mcp.tool(
    name="rss_remove_feed",
    annotations={
        "title": "Remove an RSS Feed",
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def rss_remove_feed(params: RemoveFeedInput) -> str:
    """Remove a feed from the configuration.

    Removes the feed from feeds.json and clears its cache.
    This does not delete any downloaded content — it simply stops
    the server from fetching this feed.

    Args:
        params (RemoveFeedInput): Contains the feed key to remove

    Returns:
        str: Confirmation message
    """
    _reload_config()

    if params.key not in _feeds_config:
        available = ", ".join(sorted(_feeds_config.keys()))
        return f"Feed '{params.key}' not found. Available feeds: {available}"

    title = _feeds_config[params.key].get("title", params.key)
    del _feeds_config[params.key]
    save_feeds_config(_feeds_config)

    # Clear cache
    _feed_cache.pop(params.key, None)

    return f"✓ Removed feed '{params.key}' ({title}). {len(_feeds_config)} feeds remaining."


# =============================================================================
# TOOL: LIST POSTS (browsing)
# =============================================================================

class ListPostsInput(BaseModel):
    """Input for listing posts from RSS feeds."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    feeds: Optional[list[str]] = Field(
        default=None,
        description=(
            "List of feed short names to include. "
            "E.g., ['generativelives', 'oneusefulthing']. "
            "Omit to include all feeds (or use tags to filter)."
        ),
    )
    tags: Optional[list[str]] = Field(
        default=None,
        description=(
            "Filter by tag. Includes any feed matching ANY of these tags. "
            "E.g., ['history'] returns all history-tagged feeds. "
            "Combine with 'feeds' for union of both selections."
        ),
    )
    limit: int = Field(
        default=10,
        description="Maximum number of posts to return",
        ge=1,
        le=50,
    )


@mcp.tool(
    name="rss_list_posts",
    annotations={
        "title": "List Recent Posts from RSS Feeds",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def rss_list_posts(params: ListPostsInput) -> str:
    """List recent articles from one or more RSS feeds.

    Select feeds by name, by tag, or both. Returns titles, dates,
    authors, and brief summaries sorted by date (newest first).

    Examples:
      - All feeds: omit feeds and tags
      - Specific feeds: feeds=['generativelives', 'oneusefulthing']
      - By tag: tags=['history']
      - Combined: feeds=['latentspace'], tags=['productivity']

    Args:
        params (ListPostsInput): Feed selection and limit

    Returns:
        str: Markdown-formatted list of recent posts
    """
    _reload_config()
    feed_keys = _resolve_feed_keys(params.feeds, params.tags)

    if not feed_keys:
        return "No matching feeds found. Use `rss_list_feeds` to see available feeds and tags."

    all_posts = []
    errors = []

    for feed_key in feed_keys:
        try:
            posts = await _fetch_feed(feed_key)
            all_posts.extend(posts)
        except Exception as e:
            errors.append(f"  - {feed_key}: {e}")

    # Sort all posts by date
    all_posts.sort(
        key=lambda p: p.get("published_parsed") or time.gmtime(0),
        reverse=True,
    )
    all_posts = all_posts[: params.limit]

    if not all_posts and not errors:
        return "No posts found in the selected feeds."

    # Format output
    lines = [f"## Recent Posts ({len(all_posts)} results from {len(feed_keys)} feeds)\n"]
    lines.append(f"*Feeds queried: {', '.join(feed_keys)}*\n")

    for i, post in enumerate(all_posts, 1):
        lines.append(f"### {i}. {post['title']}")
        meta = (
            f"**{post['feed_title']}** (`{post['feed_key']}`) | "
            f"**{post['author']}** | {post['published']}"
        )
        platform = post.get("extras", {}).get("platform", "")
        if platform:
            meta += f" | *{platform}*"
        lines.append(meta)

        # Show categories if WordPress detected them
        categories = post.get("extras", {}).get("categories", [])
        if categories:
            lines.append(f"Categories: {', '.join(categories)}")

        if post.get("summary"):
            lines.append(f"\n{post['summary'][:300]}...")
        if post.get("link"):
            lines.append(f"\n🔗 {post['link']}")
        lines.append("")

    if errors:
        lines.append("### ⚠️ Errors")
        lines.extend(errors)

    return "\n".join(lines)


# =============================================================================
# TOOL: GET POST (full content)
# =============================================================================

class GetPostInput(BaseModel):
    """Input for retrieving a specific post's full content."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    feed: str = Field(
        ...,
        description="Short name of the feed containing the article",
        min_length=1,
    )
    title_query: str = Field(
        ...,
        description=(
            "Keywords from the article title (case-insensitive partial match). "
            "E.g., 'ottoman archive' or 'new lens'"
        ),
        min_length=1,
    )
    format: str = Field(
        default="text",
        description="'text' for plain text (default) or 'html' for original HTML",
        pattern=r"^(text|html)$",
    )


@mcp.tool(
    name="rss_get_post",
    annotations={
        "title": "Get Full Post Content",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def rss_get_post(params: GetPostInput) -> str:
    """Retrieve the full content of a specific article by title search.

    Finds the article within a feed by partial title match and returns
    the complete text with metadata header.

    Args:
        params (GetPostInput): Feed name, title keywords, and format

    Returns:
        str: Full article content with metadata
    """
    _reload_config()

    try:
        posts = await _fetch_feed(params.feed)
    except Exception as e:
        return f"Error fetching feed '{params.feed}': {e}"

    query_lower = params.title_query.lower()

    # Try substring match first
    matches = [p for p in posts if query_lower in p["title"].lower()]

    # Fall back to all-words match
    if not matches:
        query_words = query_lower.split()
        matches = [
            p for p in posts
            if all(w in p["title"].lower() for w in query_words)
        ]

    if not matches:
        available = "\n".join(f"  - {p['title']}" for p in posts[:15])
        return (
            f"No article matching '{params.title_query}' in '{params.feed}'.\n\n"
            f"Available articles:\n{available}"
        )

    post = matches[0]
    content = post["content_html"] if params.format == "html" else post["content_text"]

    # Build header
    header_lines = [
        f"# {post['title']}\n",
        f"**Author:** {post['author']}",
        f"**Published:** {post['published']}",
        f"**Source:** {post['link']}",
        f"**Feed:** {post['feed_title']} (`{post['feed_key']}`)",
        f"**Platform:** {post.get('extras', {}).get('platform', 'unknown')}",
    ]

    # Platform-specific extras
    extras = post.get("extras", {})
    if extras.get("categories"):
        header_lines.append(f"**Categories:** {', '.join(extras['categories'])}")
    if extras.get("subtitle"):
        header_lines.append(f"**Subtitle:** {extras['subtitle']}")

    header_lines.append("\n---\n")

    if len(matches) > 1:
        others = ", ".join(m["title"] for m in matches[1:3])
        header_lines.append(f"*{len(matches)} matches found. Also: {others}*\n")

    return "\n".join(header_lines) + content


# =============================================================================
# TOOL: SEARCH POSTS (keyword search)
# =============================================================================

class SearchPostsInput(BaseModel):
    """Input for searching across RSS feeds."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str = Field(
        ...,
        description=(
            "Search keywords (case-insensitive). Searches titles and full text. "
            "E.g., 'Ottoman Turkish HTR' or 'productivity system'"
        ),
        min_length=1,
    )
    feeds: Optional[list[str]] = Field(
        default=None,
        description="Limit search to specific feeds. Omit to search all.",
    )
    tags: Optional[list[str]] = Field(
        default=None,
        description="Limit search to feeds with these tags. E.g., ['history']",
    )
    limit: int = Field(
        default=5,
        description="Maximum results to return",
        ge=1,
        le=20,
    )


@mcp.tool(
    name="rss_search_posts",
    annotations={
        "title": "Search Posts by Keyword",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def rss_search_posts(params: SearchPostsInput) -> str:
    """Search across RSS feeds by keyword.

    Searches article titles and full text content. Select specific
    feeds by name, by tag, or search everything.

    Examples:
      - Search everything: query='MCP protocol'
      - Search history feeds: query='transcription', tags=['history']
      - Search specific feeds: query='agents', feeds=['latentspace', 'oneusefulthing']

    Args:
        params (SearchPostsInput): Query, feed selection, and limit

    Returns:
        str: Markdown search results with relevance scores and excerpts
    """
    _reload_config()
    feed_keys = _resolve_feed_keys(params.feeds, params.tags)

    if not feed_keys:
        return "No matching feeds. Use `rss_list_feeds` to see available feeds and tags."

    query_lower = params.query.lower()
    query_words = query_lower.split()
    results = []
    errors = []

    for feed_key in feed_keys:
        try:
            posts = await _fetch_feed(feed_key)
        except Exception as e:
            errors.append(f"  - {feed_key}: {e}")
            continue

        for post in posts:
            title_lower = post["title"].lower()
            text_lower = post["content_text"].lower()

            # Relevance scoring
            score = 0
            for word in query_words:
                if word in title_lower:
                    score += 10  # Title matches weighted higher
                score += text_lower.count(word)

            if score > 0:
                excerpt = _extract_excerpt(post["content_text"], params.query)
                results.append({
                    "feed_key": post["feed_key"],
                    "feed_title": post["feed_title"],
                    "title": post["title"],
                    "author": post["author"],
                    "published": post["published"],
                    "link": post["link"],
                    "relevance": score,
                    "excerpt": excerpt,
                    "platform": post.get("extras", {}).get("platform", ""),
                })

    results.sort(key=lambda r: r["relevance"], reverse=True)
    results = results[: params.limit]

    if not results and not errors:
        return (
            f"No results for '{params.query}' across {len(feed_keys)} feeds: "
            f"{', '.join(feed_keys)}."
        )

    lines = [
        f"## Search: '{params.query}' ({len(results)} matches "
        f"across {len(feed_keys)} feeds)\n"
    ]

    for i, r in enumerate(results, 1):
        lines.append(f"### {i}. {r['title']}")
        lines.append(
            f"**{r['feed_title']}** (`{r['feed_key']}`) | "
            f"**{r['author']}** | {r['published']} | "
            f"Relevance: {r['relevance']}"
        )
        if r.get("excerpt"):
            lines.append(f"\n> ...{r['excerpt']}...")
        if r.get("link"):
            lines.append(f"\n🔗 {r['link']}")
        lines.append("")

    if errors:
        lines.append("### ⚠️ Fetch Errors")
        lines.extend(errors)

    return "\n".join(lines)


# =============================================================================
# ENTRY POINT
# =============================================================================

# Load config at import time so it's ready when the server starts
_reload_config()

if __name__ == "__main__":
    mcp.run()
