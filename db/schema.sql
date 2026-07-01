-- Run this once in the Supabase SQL editor (Project -> SQL Editor -> New query)
-- to provision the tables the pipeline and dashboard read/write.
-- This mirrors the local SQLite schema created automatically by pipeline/db.py
-- for offline development (see pipeline/db.py:_SQLITE_SCHEMA).

create table if not exists books (
    id bigint generated always as identity primary key,
    slug text unique not null,
    title text not null,
    base_url text not null default '',
    created_at timestamptz not null default now()
);

create table if not exists chunks (
    id bigint generated always as identity primary key,
    book_id bigint not null references books(id) on delete cascade,
    chapter text not null default '',
    position int not null default 0,
    content_type text not null default 'insight',
    text text not null,
    used_count int not null default 0,
    last_used_at timestamptz,
    created_at timestamptz not null default now()
);

create table if not exists posts (
    id bigint generated always as identity primary key,
    book_id bigint not null references books(id) on delete cascade,
    platform text not null,
    status text not null default 'draft',
    body text not null default '',
    cta_link text not null default '',
    source_chunk_ids text not null default '',
    generated_at timestamptz not null default now(),
    published_at timestamptz,
    platform_post_id text
);

create table if not exists metrics (
    id bigint generated always as identity primary key,
    post_id bigint not null references posts(id) on delete cascade,
    collected_at timestamptz not null default now(),
    impressions int not null default 0,
    reach int not null default 0,
    engagement_rate real not null default 0,
    clicks int not null default 0,
    likes int not null default 0,
    comments int not null default 0,
    shares int not null default 0
);

create table if not exists cycle_runs (
    id bigint generated always as identity primary key,
    run_at timestamptz not null default now(),
    books_processed int not null default 0,
    posts_generated int not null default 0,
    posts_published int not null default 0,
    errors text not null default ''
);

create index if not exists idx_chunks_book on chunks(book_id);
create index if not exists idx_posts_book_platform on posts(book_id, platform);
create index if not exists idx_metrics_post on metrics(post_id);
