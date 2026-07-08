"""Storage adapter.

Two interchangeable backends behind the same method set, selected by
config.DB_BACKEND:

  - SqliteDB (default): a local `local.db` file, schema created automatically
    on first use. Zero setup, good for local development/testing.
  - SupabaseDB: hosted Postgres, used when SUPABASE_URL/SUPABASE_KEY are set.
    Requires db/schema.sql to have been run once in the Supabase SQL editor.
    This is the backend the GitHub Actions cron job and the deployed
    dashboard should share.

Callers (ingest.py, generate.py, publishers, metrics.py, run_cycle.py,
dashboard/app.py) only ever call get_db() and use the methods below - they
never need to know which backend is active.
"""

import datetime
import sqlite3

import config

_SQLITE_SCHEMA = """
create table if not exists books (
    id integer primary key autoincrement,
    slug text unique not null,
    title text not null,
    base_url text not null default '',
    created_at text not null default (datetime('now'))
);

create table if not exists chunks (
    id integer primary key autoincrement,
    book_id integer not null references books(id),
    chapter text not null default '',
    position integer not null default 0,
    content_type text not null default 'insight',
    text text not null,
    used_count integer not null default 0,
    last_used_at text,
    created_at text not null default (datetime('now'))
);

create table if not exists posts (
    id integer primary key autoincrement,
    book_id integer not null references books(id),
    platform text not null,
    status text not null default 'draft',
    body text not null default '',
    cta_link text not null default '',
    source_chunk_ids text not null default '',
    generated_at text not null default (datetime('now')),
    published_at text,
    platform_post_id text
);

create table if not exists metrics (
    id integer primary key autoincrement,
    post_id integer not null references posts(id),
    collected_at text not null default (datetime('now')),
    impressions integer not null default 0,
    reach integer not null default 0,
    engagement_rate real not null default 0,
    clicks integer not null default 0,
    likes integer not null default 0,
    comments integer not null default 0,
    shares integer not null default 0
);

create table if not exists cycle_runs (
    id integer primary key autoincrement,
    run_at text not null default (datetime('now')),
    books_processed integer not null default 0,
    posts_generated integer not null default 0,
    posts_published integer not null default 0,
    errors text not null default ''
);
"""


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat()


def parse_naive_utc(dt_str):
    """Sqlite returns naive timestamp strings; Supabase/Postgres returns
    tz-aware ones (offset or trailing Z). Normalize both to naive UTC so
    callers can always subtract/compare directly."""
    dt = datetime.datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return dt


class SqliteDB:
    def __init__(self, path):
        # check_same_thread=False: get_db() caches one connection for the
        # whole process, but Streamlit runs each session/rerun in its own
        # thread. Safe here since usage is single-writer, low-concurrency.
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SQLITE_SCHEMA)
        self.conn.commit()

    def get_book(self, slug):
        row = self.conn.execute("select * from books where slug=?", (slug,)).fetchone()
        return dict(row) if row else None

    def get_or_create_book(self, slug, title, base_url=""):
        book = self.get_book(slug)
        if book:
            return book
        self.conn.execute(
            "insert into books (slug, title, base_url) values (?,?,?)",
            (slug, title, base_url),
        )
        self.conn.commit()
        return self.get_book(slug)

    def list_books(self):
        rows = self.conn.execute("select * from books order by id").fetchall()
        return [dict(r) for r in rows]

    def insert_chunks(self, book_id, chunks):
        for c in chunks:
            self.conn.execute(
                "insert into chunks (book_id, chapter, position, content_type, text) "
                "values (?,?,?,?,?)",
                (book_id, c["chapter"], c["position"], c["content_type"], c["text"]),
            )
        self.conn.commit()

    def count_chunks(self, book_id):
        row = self.conn.execute(
            "select count(*) c from chunks where book_id=?", (book_id,)
        ).fetchone()
        return row["c"]

    def get_least_used_chunk(self, book_id, content_types=None):
        if content_types:
            placeholders = ",".join("?" * len(content_types))
            query = (
                f"select * from chunks where book_id=? and content_type in ({placeholders}) "
                "order by used_count asc, position asc limit 1"
            )
            params = (book_id, *content_types)
        else:
            query = (
                "select * from chunks where book_id=? order by used_count asc, position asc limit 1"
            )
            params = (book_id,)
        row = self.conn.execute(query, params).fetchone()
        if row:
            return dict(row)
        if content_types:
            return self.get_least_used_chunk(book_id, None)
        return None

    def mark_chunk_used(self, chunk_id):
        self.conn.execute(
            "update chunks set used_count = used_count + 1, last_used_at = datetime('now') "
            "where id=?",
            (chunk_id,),
        )
        self.conn.commit()

    def get_chunks_by_ids(self, ids):
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        rows = self.conn.execute(
            f"select * from chunks where id in ({placeholders})", tuple(ids)
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_chunks(self, book_id):
        self.conn.execute("delete from chunks where book_id=?", (book_id,))
        self.conn.commit()

    def insert_post(self, post):
        row = {"status": "draft", "cta_link": "", "source_chunk_ids": "", **post}
        cur = self.conn.execute(
            "insert into posts (book_id, platform, status, body, cta_link, source_chunk_ids) "
            "values (?,?,?,?,?,?)",
            (
                row["book_id"],
                row["platform"],
                row["status"],
                row["body"],
                row["cta_link"],
                row["source_chunk_ids"],
            ),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_post(self, post_id, **fields):
        if not fields:
            return
        set_clause = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(
            f"update posts set {set_clause} where id=?", (*fields.values(), post_id)
        )
        self.conn.commit()

    def get_last_post_time(self, book_id, platform):
        row = self.conn.execute(
            "select generated_at from posts where book_id=? and platform=? "
            "order by generated_at desc limit 1",
            (book_id, platform),
        ).fetchone()
        if not row:
            return None
        return parse_naive_utc(row["generated_at"])

    def list_posts(self, limit=100):
        rows = self.conn.execute(
            """select posts.*, books.title as book_title, books.slug as book_slug
               from posts join books on books.id = posts.book_id
               order by posts.generated_at desc, posts.id desc limit ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_post(self, post_id):
        row = self.conn.execute(
            """select posts.*, books.title as book_title, books.slug as book_slug
               from posts join books on books.id = posts.book_id
               where posts.id=?""",
            (post_id,),
        ).fetchone()
        return dict(row) if row else None

    def insert_metrics(self, post_id, m):
        self.conn.execute(
            "insert into metrics "
            "(post_id, impressions, reach, engagement_rate, clicks, likes, comments, shares) "
            "values (?,?,?,?,?,?,?,?)",
            (
                post_id,
                m["impressions"],
                m["reach"],
                m["engagement_rate"],
                m["clicks"],
                m["likes"],
                m["comments"],
                m["shares"],
            ),
        )
        self.conn.commit()

    def latest_metrics(self):
        rows = self.conn.execute(
            """select m.* from metrics m
               join (select post_id, max(collected_at) mx from metrics group by post_id) latest
                 on m.post_id = latest.post_id and m.collected_at = latest.mx"""
        ).fetchall()
        return {r["post_id"]: dict(r) for r in rows}

    def insert_cycle_run(self, run):
        row = {"books_processed": 0, "posts_generated": 0, "posts_published": 0, "errors": "", **run}
        self.conn.execute(
            "insert into cycle_runs (books_processed, posts_generated, posts_published, errors) "
            "values (?,?,?,?)",
            (row["books_processed"], row["posts_generated"], row["posts_published"], row["errors"]),
        )
        self.conn.commit()

    def list_cycle_runs(self, limit=20):
        rows = self.conn.execute(
            "select * from cycle_runs order by run_at desc limit ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


class SupabaseDB:
    """Mirrors SqliteDB's method set against a Supabase Postgres project.

    Not exercised against a live project in this session (no Supabase
    credentials were available) - it follows the documented supabase-py v2
    API. Run db/schema.sql first, then smoke-test with pipeline/ingest.py
    and pipeline/run_cycle.py before trusting it in the cron job.
    """

    def __init__(self, url, key):
        from supabase import create_client

        self.client = create_client(url, key)

    def get_book(self, slug):
        res = self.client.table("books").select("*").eq("slug", slug).limit(1).execute()
        return res.data[0] if res.data else None

    def get_or_create_book(self, slug, title, base_url=""):
        book = self.get_book(slug)
        if book:
            return book
        res = (
            self.client.table("books")
            .insert({"slug": slug, "title": title, "base_url": base_url})
            .execute()
        )
        return res.data[0]

    def list_books(self):
        res = self.client.table("books").select("*").order("id").execute()
        return res.data

    def insert_chunks(self, book_id, chunks):
        rows = [{"book_id": book_id, **c} for c in chunks]
        if rows:
            self.client.table("chunks").insert(rows).execute()

    def count_chunks(self, book_id):
        res = (
            self.client.table("chunks")
            .select("id", count="exact")
            .eq("book_id", book_id)
            .execute()
        )
        return res.count or 0

    def get_least_used_chunk(self, book_id, content_types=None):
        q = self.client.table("chunks").select("*").eq("book_id", book_id)
        if content_types:
            q = q.in_("content_type", content_types)
        res = q.order("used_count").order("position").limit(1).execute()
        if res.data:
            return res.data[0]
        if content_types:
            return self.get_least_used_chunk(book_id, None)
        return None

    def mark_chunk_used(self, chunk_id):
        res = (
            self.client.table("chunks")
            .select("used_count")
            .eq("id", chunk_id)
            .limit(1)
            .execute()
        )
        used_count = (res.data[0]["used_count"] if res.data else 0) + 1
        self.client.table("chunks").update(
            {"used_count": used_count, "last_used_at": _now_iso()}
        ).eq("id", chunk_id).execute()

    def get_chunks_by_ids(self, ids):
        if not ids:
            return []
        res = self.client.table("chunks").select("*").in_("id", ids).execute()
        return res.data

    def delete_chunks(self, book_id):
        self.client.table("chunks").delete().eq("book_id", book_id).execute()

    def insert_post(self, post):
        row = {"status": "draft", "cta_link": "", "source_chunk_ids": "", **post}
        res = self.client.table("posts").insert(row).execute()
        return res.data[0]["id"]

    def update_post(self, post_id, **fields):
        if not fields:
            return
        self.client.table("posts").update(fields).eq("id", post_id).execute()

    def get_last_post_time(self, book_id, platform):
        res = (
            self.client.table("posts")
            .select("generated_at")
            .eq("book_id", book_id)
            .eq("platform", platform)
            .order("generated_at", desc=True)
            .limit(1)
            .execute()
        )
        if not res.data:
            return None
        return parse_naive_utc(res.data[0]["generated_at"])

    def list_posts(self, limit=100):
        res = (
            self.client.table("posts")
            .select("*, books(title, slug)")
            .order("generated_at", desc=True)
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )
        out = []
        for r in res.data:
            book = r.pop("books", None) or {}
            r["book_title"] = book.get("title", "")
            r["book_slug"] = book.get("slug", "")
            out.append(r)
        return out

    def get_post(self, post_id):
        res = (
            self.client.table("posts")
            .select("*, books(title, slug)")
            .eq("id", post_id)
            .limit(1)
            .execute()
        )
        if not res.data:
            return None
        r = res.data[0]
        book = r.pop("books", None) or {}
        r["book_title"] = book.get("title", "")
        r["book_slug"] = book.get("slug", "")
        return r

    def insert_metrics(self, post_id, m):
        self.client.table("metrics").insert({"post_id": post_id, **m}).execute()

    def latest_metrics(self):
        res = self.client.table("metrics").select("*").order("collected_at", desc=True).execute()
        latest = {}
        for row in res.data:
            if row["post_id"] not in latest:
                latest[row["post_id"]] = row
        return latest

    def insert_cycle_run(self, run):
        row = {"books_processed": 0, "posts_generated": 0, "posts_published": 0, "errors": "", **run}
        self.client.table("cycle_runs").insert(row).execute()

    def list_cycle_runs(self, limit=20):
        res = (
            self.client.table("cycle_runs")
            .select("*")
            .order("run_at", desc=True)
            .limit(limit)
            .execute()
        )
        return res.data


_db_instance = None


def get_db():
    global _db_instance
    if _db_instance is not None:
        return _db_instance
    if config.DB_BACKEND == "supabase":
        _db_instance = SupabaseDB(config.SUPABASE_URL, config.SUPABASE_KEY)
    else:
        _db_instance = SqliteDB(config.SQLITE_PATH)
    return _db_instance
