"""Reading a pool page's free text with a model: the `extract_pool_notes` job kind.

The parser handles everything the page marks up. What's left is prose: "the pool is
undergoing renovations", a list of fees, lane availability written as sentences. This
module defines what we ask the model, the shape of its answer, when a job is queued,
and the checks that keep an invented answer out of the catalog.

The model never supplies dates, and every claim must come with the sentence it is based
on, copied from the page. Claims whose sentence isn't on the page are dropped.
"""

import json
import re
import unicodedata
from datetime import date, datetime, time
from typing import Any, Literal

from pydantic import BaseModel
from sqlmodel import Session, col, select

from app.llm import kinds, queue
from app.llm.kinds import JobKind
from app.models.llm import LlmJob
from app.models.pool import Access, DayOfWeek, NoteKind
from app.models.scraper import PageSnapshot
from app.scraper.parsing import ParsedPool
from app.scraper.policy import MONTREAL

KIND = "extract_pool_notes"
BUDGET = "scraper"
# Bump when the instructions or the answer's shape change, so pages read by older
# instructions are read again (like PARSER_VERSION). Kept in each job's input.
# 2: partial closures.
NOTES_VERSION = 2


class LaneSlot(BaseModel):
    weekday: DayOfWeek
    start_time: time
    end_time: time
    lane_count: int | None  # how many lanes are set aside, when the text says
    quote: str  # the sentence or line this comes from, copied exactly


class Note(BaseModel):
    kind: NoteKind
    quote: str  # copied exactly from the page, in its original language
    language: Literal["en", "fr"]
    possibly_stale: bool = False  # refers to a time that has clearly passed
    needs_review: bool = False  # ambiguous, or contradicts something else on the page


class PartialClosure(BaseModel):
    quote: str  # copied exactly from the page, in its original language
    # Does it stop or reduce lane (lap) swimming? "unclear" when the text doesn't say.
    affects_lane_swimming: Literal["yes", "no", "unclear"]


class PoolNotes(BaseModel):
    """What the free text of one pool page says."""

    # The sentence saying the whole pool is closed right now (renovation...), if any.
    closure_quote: str | None
    access: Access
    fees_quote: str | None  # the line(s) with the main prices, when access is paid
    external_schedule_url: str | None  # where the schedule is, when it's on another site
    lane_slots: list[LaneSlot]
    notes: list[Note]
    # Part of the facility closed while the rest stays open. Defaults to empty so answers
    # stored before NOTES_VERSION 2 still load.
    partial_closures: list[PartialClosure] = []


INSTRUCTIONS = """\
You read the free text of a public swimming pool's page on montreal.ca and report what
it says, as JSON. Report only what the text states. Never guess, and never use outside
knowledge about the pool.

Rules:
- Every "quote" must be copied character for character from the text below (a full
  sentence or line). Keep its language: do not translate French.
- closure_quote: the sentence saying the WHOLE pool is closed or unavailable NOW
  (renovations, repairs, closed until further notice). null if the text doesn't say that.
  A normal seasonal closing of an outdoor pool is not a closure.
- partial_closures: one entry per sentence saying that only PART of the facility is
  closed now (one basin, the diving pool, some lanes) while the rest stays open.
  - affects_lane_swimming: "yes" if the text says lane (lap) swimming is cancelled or
    reduced because of it, "no" if it says lane swimming continues or the closed part is
    clearly not where lanes are held, "unclear" otherwise.
- access: "free" if the text says admission is free, "paid" if it lists prices or says
  admission is charged, otherwise "unknown".
- fees_quote: when access is "paid", the line(s) giving the main admission prices.
- external_schedule_url: a URL from the text, only if the text says the schedule is
  published there. Otherwise null.
- lane_slots: only if the text gives days and times when lanes are set aside for lane
  (lap) swimming. One entry per day and time range, times in 24-hour HH:MM. If the text
  repeats a day or seems to contain a mistake, report it exactly as written: do not fix it.
- notes: other things a swimmer should know before going (rules about who may come,
  a schedule change, something that applies only on some days). Skip general rules
  (swimwear, showers, water quality) and anything already covered above.
  - kind: "closure", "lanes", "access", "hours" or "general".
  - possibly_stale: true if it refers to a date or season that is clearly over.
  - needs_review: true if it is ambiguous or contradicts another part of the text.
- Empty lists and nulls are normal: most pages have little to report.

Answer with one JSON object matching this JSON Schema, and nothing else:
"""


def build_prompt(data: dict[str, Any]) -> str:
    schema = json.dumps(PoolNotes.model_json_schema(), separators=(",", ":"))
    return (
        f"{INSTRUCTIONS}{schema}\n\n"
        f"Today's date: {data['today']}\n"
        f"Pool: {data['pool_name']} ({data['pool_type']})\n\n"
        f"Text of the page:\n---\n{data['text']}\n---\n"
    )


extract_pool_notes = kinds.register(JobKind(KIND, build_prompt, PoolNotes))


def ensure_job(session: Session, snapshot: PageSnapshot, parsed: ParsedPool, now: datetime) -> None:
    """Make sure this page version has a model job for its free text, if it has any text.

    A version whose free text is the same as an earlier version's shares that version's
    job: the text was already read, so it isn't paid for again.
    """
    if not parsed.notes_text.strip():
        return
    if snapshot.llm_job_id is not None:
        if _read_by_current_instructions(session.get(LlmJob, snapshot.llm_job_id)):
            return
        # Read by older instructions: read again. The catalog keeps the old reading
        # until the new job has succeeded.
        snapshot.notes_imported_at = None
    candidates = session.exec(
        select(PageSnapshot.llm_job_id)
        .where(
            PageSnapshot.target_id == snapshot.target_id,
            PageSnapshot.notes_hash == snapshot.notes_hash,
            col(PageSnapshot.llm_job_id).is_not(None),
        )
        .distinct()
    ).all()
    same_text = next(
        (
            job_id
            for job_id in candidates
            if _read_by_current_instructions(session.get(LlmJob, job_id))
        ),
        None,
    )
    if same_text is not None:
        snapshot.llm_job_id = same_text
    else:
        job = queue.enqueue(
            session,
            kind=KIND,
            budget=BUDGET,
            input={
                "pool_name": parsed.name,
                "pool_type": parsed.pool_type_name or parsed.pool_type_code or "swimming pool",
                "today": now.astimezone(MONTREAL).date().isoformat(),
                "text": parsed.notes_text,
                "version": NOTES_VERSION,
            },
            # A page announcing something gets read before routine text.
            priority=10 if parsed.alerts else 0,
            not_before=now,
        )
        snapshot.llm_job_id = job.id
    session.add(snapshot)
    session.flush()


def _read_by_current_instructions(job: LlmJob | None) -> bool:
    return job is not None and (job.input or {}).get("version", 1) >= NOTES_VERSION


def check_meaning(notes: PoolNotes, source_text: str) -> tuple[PoolNotes, list[str]]:
    """Keep only what the page backs up. Returns the cleaned notes and what was dropped.

    The worker already checked the answer's shape. This checks its content against the
    text the model was given, which is the only defence against an invented "fact".
    """
    haystack = _normalise(source_text)
    dropped: list[str] = []

    def backed(quote: str | None, what: str) -> bool:
        if quote and _normalise(quote) in haystack:
            return True
        if quote:
            dropped.append(f"{what}: quote not found on the page: {quote[:80]!r}")
        return False

    closure = notes.closure_quote if backed(notes.closure_quote, "closure") else None
    fees = notes.fees_quote if backed(notes.fees_quote, "fees") else None
    url = notes.external_schedule_url
    if url and url.rstrip("/").casefold() not in source_text.casefold():
        dropped.append(f"schedule link not found on the page: {url}")
        url = None

    lanes: list[LaneSlot] = []
    seen: set[tuple[DayOfWeek, time, time]] = set()
    for slot in notes.lane_slots:
        key = (slot.weekday, slot.start_time, slot.end_time)
        if not backed(slot.quote, f"lane slot {slot.weekday.value}"):
            continue
        if slot.end_time <= slot.start_time:
            dropped.append(f"lane slot {slot.weekday.value}: ends before it starts")
        elif key in seen:
            dropped.append(
                f"lane slot {slot.weekday.value} {slot.start_time:%H:%M} is listed twice"
            )
        else:
            seen.add(key)
            lanes.append(slot)
    kept_notes = [note for note in notes.notes if backed(note.quote, f"{note.kind.value} note")]
    partial = [p for p in notes.partial_closures if backed(p.quote, "partial closure")]
    cleaned = PoolNotes(
        closure_quote=closure,
        access=notes.access,
        fees_quote=fees,
        external_schedule_url=url,
        lane_slots=lanes,
        notes=kept_notes,
        partial_closures=partial,
    )
    return cleaned, dropped


def today_in_montreal(now: datetime) -> date:
    return now.astimezone(MONTREAL).date()


def _normalise(text: str) -> str:
    """Ignore differences a model introduces when copying: spacing, curly quotes, case."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[–—]", "-", text)
    return " ".join(text.split())
