"""Small, append-only ledger of successful renders. Never stores media or titles.

The ledger deliberately has no foreign key to projects. Project deletion and
retention must not erase production statistics. The additive schema remains
readable by older releases (which simply ignore these tables).
"""
from datetime import date, datetime, time, timedelta
import calendar
import logging
import math

LOG = logging.getLogger("aas")

PERIODS = ("day", "week", "month", "year")
MODES = ("all", "affiliate", "sharing")
FRAMEWORKS = ("AIDA", "PAS", "BAB")


def init(con):
    con.execute("""CREATE TABLE IF NOT EXISTS production_renders (
        sequence INTEGER PRIMARY KEY,
        project_id TEXT NOT NULL,
        output_id TEXT NOT NULL,
        rendered_at REAL NOT NULL,
        mode TEXT NOT NULL,
        framework TEXT NOT NULL,
        UNIQUE(project_id, output_id)
    )""")
    con.execute("CREATE INDEX IF NOT EXISTS production_by_date ON production_renders(rendered_at)")
    con.execute("CREATE INDEX IF NOT EXISTS production_by_project ON production_renders(project_id, rendered_at, sequence)")
    con.execute("""CREATE TABLE IF NOT EXISTS production_publications (
        project_id TEXT NOT NULL,
        output_id TEXT NOT NULL,
        published_at REAL,
        mode TEXT NOT NULL,
        revision INTEGER NOT NULL,
        PRIMARY KEY(project_id, output_id)
    )""")
    con.execute("CREATE INDEX IF NOT EXISTS publication_by_date ON production_publications(published_at)")
    con.execute("CREATE TABLE IF NOT EXISTS production_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.execute("INSERT OR IGNORE INTO production_meta VALUES('started_at',?)",
                (datetime.now().astimezone().isoformat(timespec="seconds"),))


def record_project(con, project):
    """Called in the same transaction as a successful render or deletion.

    Safe to replay on startup/rollback: the stable output ID is the dedupe key.
    Old output records lacking a usable date are not assigned invented dates.
    """
    settings = project.get("settings") or {}
    project_mode = "sharing" if settings.get("content_mode") == "sharing" else "affiliate"
    for output in project.get("outputs") or []:
        if not isinstance(output, dict):
            continue
        oid = output.get("id")
        try:
            if not isinstance(oid, str) or not oid:
                raise ValueError("missing output id")
            stamp = datetime.fromisoformat(output["created_at"]).timestamp()
            if not math.isfinite(stamp):
                raise ValueError("invalid date")
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            LOG.debug("Production record skipped: missing usable output metadata project=%s", project.get("id"))
            continue
        mode = "sharing" if output.get("sharing_profile") else project_mode
        framework = settings.get("framework", "")
        if mode == "sharing":
            framework = "Sharing"
        elif framework not in FRAMEWORKS:
            framework = ""
        con.execute("""INSERT INTO production_renders(project_id,output_id,rendered_at,mode,framework)
            VALUES(?,?,?,?,?) ON CONFLICT(project_id,output_id) DO NOTHING""",
                    (project["id"], oid, stamp, mode, framework))


class PublicationConflict(Exception):
    pass


def publication_state(stamp=None, revision=0):
    return {"published_at": datetime.fromtimestamp(stamp).astimezone().isoformat(timespec="seconds")
            if stamp is not None else None, "publication_revision": revision}


def publication_states(con, project_id=None):
    sql = "SELECT s.project_id,s.output_id,s.published_at,s.revision FROM production_publications s"
    args = ()
    if project_id is None:
        sql += " JOIN projects p ON p.id=s.project_id"
    else:
        sql += " WHERE s.project_id=?"
        args = (project_id,)
    states = {}
    for pid, oid, stamp, revision in con.execute(sql, args):
        states.setdefault(pid, {})[oid] = publication_state(stamp, revision)
    return states


def set_publication(con, project, output, published, expected_revision, timestamp=None):
    """An independent, versioned manual status; never mutates project or media."""
    pid, oid = project["id"], output["id"]
    row = con.execute("SELECT published_at,revision,mode FROM production_publications WHERE project_id=? AND output_id=?",
                      (pid, oid)).fetchone()
    stamp, revision = row[:2] if row else (None, 0)
    if (stamp is not None) == published and expected_revision == revision:
        return publication_state(stamp, revision)
    if expected_revision != revision:
        raise PublicationConflict("Status publikasi berubah di perangkat lain. Muat ulang lalu coba lagi.")
    if row:
        mode = row[2]
    else:
        recorded = con.execute("SELECT mode FROM production_renders WHERE project_id=? AND output_id=?", (pid, oid)).fetchone()
        mode = recorded[0] if recorded else ("sharing" if output.get("sharing_profile") or
                (project.get("settings") or {}).get("content_mode") == "sharing" else "affiliate")
    stamp = (datetime.now().timestamp() if timestamp is None else timestamp) if published else None
    revision += 1
    con.execute("""INSERT INTO production_publications(project_id,output_id,published_at,mode,revision)
        VALUES(?,?,?,?,?) ON CONFLICT(project_id,output_id) DO UPDATE SET
        published_at=excluded.published_at,revision=excluded.revision""", (pid, oid, stamp, mode, revision))
    return publication_state(stamp, revision)


def bounds(period, anchor):
    """Calendar periods on the Studio laptop's local clock (Monday–Sunday)."""
    if period == "day":
        return anchor, anchor + timedelta(days=1)
    if period == "week":
        start = anchor-timedelta(days=anchor.weekday())
        return start, start+timedelta(days=7)
    if period == "month":
        start = anchor.replace(day=1)
        return start, start+timedelta(days=calendar.monthrange(start.year, start.month)[1])
    if period == "year":
        return date(anchor.year, 1, 1), date(anchor.year+1, 1, 1)
    raise ValueError("Periode tidak valid.")


def midnight(day):
    return datetime.combine(day, time.min).timestamp()


def buckets(period, start):
    if period == "day":
        return [{"label": f"{h:02d}", "affiliate": 0, "sharing": 0, "renders": 0, "published": 0}
                for h in range(0, 24, 3)]
    if period == "week":
        labels = ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")
    elif period == "month":
        days = calendar.monthrange(start.year, start.month)[1]
        labels = [str(d) if d == days else f"{d}–{min(d+6, days)}" for d in range(1, days+1, 7)]
    else:
        labels = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
    return [{"label": label, "affiliate": 0, "sharing": 0, "renders": 0, "published": 0} for label in labels]


def bucket_index(period, local, start):
    if period == "day":
        return local.hour // 3
    if period == "week":
        return (local.date()-start).days
    if period == "month":
        return (local.day-1)//7
    return local.month-1


def overview(con, period, mode, anchor=None, today=None):
    today = today or date.today()
    anchor = anchor or today
    if mode not in MODES or period not in PERIODS or not date(1901, 1, 1) <= anchor <= today or today.year > 9997:
        raise ValueError("Periode atau tanggal tidak valid.")
    start, end = bounds(period, anchor)
    until = min(end, today+timedelta(days=1))
    points = buckets(period, start)
    completed = {"affiliate": 0, "sharing": 0}
    framework = {k: 0 for k in FRAMEWORKS}
    render_count = 0
    # A first render is the earliest successful output over the entire ledger,
    # not the first render inside the selected period. Sequence breaks ties.
    query = """SELECT r.rendered_at,r.mode,r.framework,
        NOT EXISTS(SELECT 1 FROM production_renders older
            WHERE older.project_id=r.project_id AND
            (older.rendered_at,older.sequence)<(r.rendered_at,r.sequence)) AS first_render
        FROM production_renders r WHERE r.rendered_at>=? AND r.rendered_at<?"""
    params = [midnight(start), midnight(until)]
    if mode != "all":
        query += " AND r.mode=?"
        params.append(mode)
    for stamp, content_mode, kind, first in con.execute(query, params):
        local = datetime.fromtimestamp(stamp)
        entry = points[bucket_index(period, local, start)]
        render_count += 1
        entry["renders"] += 1
        if first:
            completed[content_mode] += 1
            entry[content_mode] += 1
            if content_mode == "affiliate" and kind in framework:
                framework[kind] += 1
    published = 0
    query = "SELECT published_at FROM production_publications WHERE published_at>=? AND published_at<?"
    if mode != "all":
        query += " AND mode=?"
    for (stamp,) in con.execute(query, params):
        points[bucket_index(period, datetime.fromtimestamp(stamp), start)]["published"] += 1
        published += 1
    # Draft is a live count. A rendered project stays completed even while
    # re-rendering, and legacy outputs with missing timestamps are not drafts.
    draft_sql = """SELECT COUNT(*) FROM projects p
        WHERE NOT EXISTS(SELECT 1 FROM production_renders r WHERE r.project_id=p.id)
        AND COALESCE(json_array_length(p.body,'$.outputs'),0)=0"""
    args = []
    if mode != "all":
        draft_sql += " AND (CASE WHEN json_extract(p.body,'$.settings.content_mode')='sharing' THEN 'sharing' ELSE 'affiliate' END)=?"
        args.append(mode)
    draft = con.execute(draft_sql, args).fetchone()[0]
    count = sum(completed.values())
    tracking = con.execute("SELECT value FROM production_meta WHERE key='started_at'").fetchone()
    return {
        "period": period, "mode": mode, "start": start.isoformat(),
        "end": (end-timedelta(days=1)).isoformat(), "today": today.isoformat(),
        "previous": (start-timedelta(days=1)).isoformat() if start > date(1901,1,1) else None,
        "next": end.isoformat() if end <= today else None,
        "draft": draft, "completed": count, "renders": render_count, "published": published,
        "rerenders": render_count-count, "days": (until-start).days,
        "distribution": completed, "frameworks": framework,
        "buckets": points, "tracking_since": tracking[0] if tracking else None,
    }
