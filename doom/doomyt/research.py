"""Draft an episode's facts.md with Claude + web search. You review it before any video is made."""
from datetime import date

UNREVIEWED = "STATUS: UNREVIEWED"

SYSTEM = """You research facts for a fan-made YouTube explainer about a Marvel movie.

Rules:
- Use web search. Prefer official sources (Marvel.com, Disney, studio press releases, verified
  social accounts of Marvel Studios or the filmmakers) and major trade press (Variety, The Hollywood
  Reporter, Deadline, IGN, Empire).
- Every bullet must be a single, checkable fact followed by its source URL in parentheses.
- Mark anything that is not officially confirmed with the prefix "RUMOR:" or "THEORY:", and still give
  the source. Never present a rumor as fact. Skip leaks of unreleased footage.
- Write 15-30 bullets, grouped under short "## " headings in the order a video would cover them.
- Under each heading, after its bullets, add 1-3 lines choosing images that show that part, one of:
    image: commons | <search for a real, freely licensed photo on Wikimedia Commons, e.g. an actor at Comic-Con>
    image: ai | <one-sentence scene for an image AI: no real people, no named Marvel characters or costumes>
  These lines are not bullets and need no source.
- After the image lines of a heading, you may add a line "screenshot idea: <which official trailer/poster
  moment would fit>" so the user can add their own screenshot.
- Plain markdown only. No introduction or conclusion text outside the bullets."""


def draft_facts(movie: str, release_date: str, ep: dict) -> str:
    import anthropic

    client = anthropic.Anthropic()
    task = (f"Movie: {movie} (release date on file: {release_date}; verify it).\n"
            f"Today: {date.today().isoformat()}\n"
            f"Episode: {ep['title']}\nAngle: {ep['angle']}\n\n"
            "Research the facts this episode needs.")
    messages = [{"role": "user", "content": task}]
    for _ in range(5):  # server-side search can pause long turns; resume with the same history
        resp = client.beta.messages.create(
            model="claude-opus-5-5",
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium"},
            system=SYSTEM,
            tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 12}],
            messages=messages,
        )
        if resp.stop_reason == "refusal":
            raise SystemExit("Claude declined this research request.")
        if resp.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": resp.content})
    body = "".join(b.text for b in resp.content if b.type == "text").strip()
    return (f"{UNREVIEWED}\n"
            "<!-- Check every bullet against its source. Delete anything wrong or unsourced.\n"
            "     Then delete the STATUS line above. Videos are only made from reviewed facts. -->\n\n"
            f"# {ep['title']}\n_Researched {date.today().isoformat()}_\n\n{body}\n")
