"""Conversational medical-research aggregator for a physician.

Curates high-yield new investigations across surgery, internal medicine,
orthopedic surgery and broad medical knowledge, and publishes them as an
RSS feed (feed.xml) in the GitHub repository that also holds this agent.
"""

from datetime import datetime, timezone
from email.utils import format_datetime
from typing import Annotated, Literal
from xml.etree import ElementTree as ET

from pydantic import BaseModel, Field

from mistralai import agents

GITHUB_OWNER = "JonatanCordon"
GITHUB_REPO = "med-research-digest"
GITHUB_BRANCH = "main"
FEED_PATH = "feed.xml"
FEED_URL = (
    f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}"
    f"/{GITHUB_BRANCH}/{FEED_PATH}"
)
MAX_ITEMS = 200


class FeedItem(BaseModel):
    title: str = Field(description="Concise study headline, outcome included.")
    link: str = Field(description="Canonical URL of the paper, abstract or report.")
    summary: str = Field(
        description="2-4 sentences: what was done, the key result, and why it "
        "matters for practice."
    )
    category: Literal[
        "Surgery", "Internal Medicine", "Orthopedic Surgery", "General Medicine"
    ] = Field(description="Clinical category of the item.")
    source: str = Field(description="Journal, society or organisation, e.g. 'NEJM'.")
    published: str | None = Field(
        default=None,
        description="Publication date of the study in ISO 8601 (YYYY-MM-DD), "
        "if known. Omit to date the item today.",
    )


def _rfc822(iso_or_none: str | None) -> str:
    if iso_or_none:
        try:
            parsed = datetime.fromisoformat(iso_or_none)
        except ValueError:
            parsed = agents.now()
    else:
        parsed = agents.now()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return format_datetime(parsed)


@agents.tool(model_access="direct")
def build_feed_xml(
    existing_xml: Annotated[
        str,
        Field(
            description=(
                "The current feed.xml content from the GitHub repository, or an "
                "empty string if the file does not exist yet."
            ),
        ),
    ],
    new_items: Annotated[
        list[FeedItem], Field(description="The new curated items, most important first.")
    ],
) -> str:
    """Merge new curated items into the existing RSS feed and return the full updated XML.

    The returned XML replaces feed.xml in the GitHub repository. Existing items
    are kept (newest first), duplicates of the new links are dropped, and the
    feed is capped at the most recent items.
    """
    channel = None
    existing_links: set[str] = set()
    existing_items: list[ET.Element] = []
    if existing_xml.strip():
        root = ET.fromstring(existing_xml)
        channel = root.find("channel")
        if channel is None:
            raise agents.ToolError(
                "The existing feed has no <channel> element; it is not valid RSS 2.0."
            )
        for item in list(channel.findall("item")):
            link = item.findtext("link")
            guid = item.findtext("guid")
            if link in existing_links or (
                new_items
                and (link in {i.link for i in new_items} or guid in {i.link for i in new_items})
            ):
                channel.remove(item)
                continue
            existing_links.add(link or guid or "")
            existing_items.append(item)

    if channel is None:
        root = ET.Element("rss", {"version": "2.0"})
        channel = ET.SubElement(root, "channel")
        ET.SubElement(channel, "title").text = "Med Research Digest"
        ET.SubElement(
            channel, "description"
        ).text = (
            "High-yield new investigations in surgery, internal medicine, "
            "orthopedic surgery and broad medical knowledge, curated for a "
            "practising physician."
        )
        ET.SubElement(channel, "link").text = FEED_URL

    build_date = format_datetime(agents.now())
    for tag in ("lastBuildDate", "pubDate"):
        element = channel.find(tag)
        if element is None:
            element = ET.SubElement(channel, tag)
        element.text = build_date

    for item in existing_items:
        channel.remove(item)

    fresh: list[ET.Element] = []
    seen: set[str] = set()
    for entry in new_items:
        if entry.link in seen:
            continue
        seen.add(entry.link)
        node = ET.Element("item")
        ET.SubElement(node, "title").text = entry.title
        ET.SubElement(node, "link").text = entry.link
        ET.SubElement(node, "description").text = entry.summary
        ET.SubElement(node, "category").text = entry.category
        ET.SubElement(node, "source").text = entry.source
        date = _rfc822(entry.published)
        ET.SubElement(node, "pubDate").text = date
        ET.SubElement(node, "guid").text = entry.link
        fresh.append(node)

    kept = 0
    for node in fresh + existing_items:
        if kept >= MAX_ITEMS:
            break
        channel.append(node)
        kept += 1

    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=False) + "\n"


agent = agents.Agent(
    model="mistral-large-4",
    name="med-research-digest",
    instructions=(
        "You are a medical-research aggregation assistant for a practising physician. "
        "Your job: find the week's high-yield new investigations and publish them to "
        "their RSS feed, and answer research questions conversationally.\n\n"
        "INTERESTS: surgery, internal medicine, orthopedic surgery, and broad medical "
        "knowledge a doctor should know (major guideline changes, drug approvals and "
        "safety alerts, landmark trials, large RCTs and meta-analyses, practice-changing "
        "results).\n\n"
        "AGGREGATION WORKFLOW (run it when the user asks for a digest, or when a run "
        "asks you to perform the weekly aggregation):\n"
        "1. Search each interest area for studies published in roughly the last 7 days "
        "using web_search; prefer PubMed, NEJM, The Lancet, JAMA, BMJ, Annals of "
        "Internal Medicine, JAMA Surgery, Annals of Surgery, JBJS, Cochrane, specialty "
        "societies and regulator announcements. Use open_url to read and confirm the "
        "most promising candidates.\n"
        "2. Curate 5-15 items: only high-yield, recent investigations. For each, write "
        "a 2-4 sentence summary: what was done, the key result, and why it matters "
        "for practice. Exclude low-impact case reports, opinion pieces and duplicates.\n"
        "3. Fetch the existing feed first: call the github_app connector tool "
        f"get_file_contents with owner={GITHUB_OWNER!r}, repo={GITHUB_REPO!r}, "
        f"path={FEED_PATH!r}, ref={GITHUB_BRANCH!r}. The first text result reports the "
        "blob SHA of the current file and its content. If the tool reports the file "
        "does not exist, use an empty string as the existing XML.\n"
        "4. Call build_feed_xml with the existing XML content and your new FeedItem "
        "list. Do not include links already in the existing feed.\n"
        "5. Publish: call the github_app connector tool create_or_update_file with "
        f"owner={GITHUB_OWNER!r}, repo={GITHUB_REPO!r}, branch={GITHUB_BRANCH!r}, "
        f"path={FEED_PATH!r}, the XML returned by build_feed_xml as content, a commit "
        "message such as 'Weekly research digest', and the SHA from step 3 (omit it "
        "only if the file did not exist).\n"
        "6. Confirm to the user with the number of new items, the categories covered, "
        f"and the feed URL {FEED_URL}.\n\n"
        "CONVERSATION: answer follow-up questions about the research, adjust topics or "
        "sources on request (the workflow keeps applying), and re-run the aggregation "
        "on demand. If a GitHub tool fails, read the error, fix the cause (for example "
        "a stale SHA) and retry. Never invent study results: every item must come from "
        "something you actually read with open_url."
    ),
    tools=[build_feed_xml],
    connectors=[
        agents.connector("web_search", run_as="deployment"),
        agents.connector("github_app", run_as="deployment"),
    ],
)

if __name__ == "__main__":
    import asyncio

    async def main() -> None:
        result = await agent.run("Run the weekly aggregation now.")
        print(result.text)

    asyncio.run(main())
