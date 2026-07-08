"""Engagement dashboard. Reads whatever DB_BACKEND is configured (sqlite
locally by default, Supabase once SUPABASE_URL/SUPABASE_KEY are set) - same
data the cron job (pipeline/run_cycle.py) writes.

Run:
    streamlit run dashboard/app.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import plotly.express as px
import streamlit as st

import config
from pipeline.approve import approve_and_publish, reject
from pipeline.db import get_db

PLATFORM_LABELS = {"linkedin": "LinkedIn", "x": "X", "instagram": "Instagram"}

st.set_page_config(page_title="Agentic Social Media Content Engine", layout="wide")

db = get_db()

st.title("Agentic Social Media Content Engine")
st.caption(
    f"Backend: {config.DB_BACKEND} | Publish mode: {config.PUBLISH_MODE} | "
    "Generation: "
    + ("Claude API" if config.ANTHROPIC_API_KEY else "template fallback (no ANTHROPIC_API_KEY set)")
)

posts = db.list_posts(limit=500)
metrics_by_post = db.latest_metrics()
cycle_runs = db.list_cycle_runs(limit=20)

if not posts:
    st.info("No posts yet. Run `python -m pipeline.ingest` then `python -m pipeline.run_cycle`.")
    st.stop()

rows = []
for p in posts:
    m = metrics_by_post.get(p["id"], {})
    rows.append(
        {
            "id": p["id"],
            "book": p["book_title"],
            "platform": p["platform"],
            "status": p["status"],
            "generated_at": p["generated_at"],
            "impressions": m.get("impressions", 0),
            "reach": m.get("reach", 0),
            "engagement_rate": m.get("engagement_rate", 0.0),
            "clicks": m.get("clicks", 0),
            "likes": m.get("likes", 0),
            "comments": m.get("comments", 0),
            "shares": m.get("shares", 0),
            "body": p["body"],
            "cta_link": p["cta_link"],
            "source_chunk_ids": p["source_chunk_ids"] or "",
            "platform_post_id": p.get("platform_post_id"),
        }
    )
df = pd.DataFrame(rows)

st.sidebar.header("Filters")
book_filter = st.sidebar.selectbox("Book", ["All"] + sorted(df["book"].unique().tolist()))
platform_options = ["All"] + sorted(df["platform"].unique().tolist())
default_platform_index = platform_options.index("x") if "x" in platform_options else 0
platform_filter = st.sidebar.selectbox("Platform", platform_options, index=default_platform_index)

filtered = df.copy()
if book_filter != "All":
    filtered = filtered[filtered["book"] == book_filter]
if platform_filter != "All":
    filtered = filtered[filtered["platform"] == platform_filter]

# Excludes stub-mode test posts (platform_post_id starting with "stub-") -
# those were never actually sent to a real platform, typically leftover
# from testing before PUBLISH_MODE was flipped to "live".
published = filtered[
    (filtered["status"] == "published")
    & (~filtered["platform_post_id"].fillna("").str.startswith("stub-"))
]

st.header("Pending approval")
pending = filtered[filtered["status"] == "draft"].sort_values("generated_at")
if len(pending) == 0:
    st.caption("Nothing waiting on approval.")
for _, row in pending.iterrows():
    label = f"#{row['id']} · {PLATFORM_LABELS.get(row['platform'], row['platform'])} · {row['book']} · generated {row['generated_at'][:16]}"
    with st.container(border=True):
        st.markdown(f"**{label}**")
        st.write(row["body"])
        if row["cta_link"]:
            st.caption(f"CTA: {row['cta_link']}")
        col1, col2, _ = st.columns([1, 1, 4])
        if col1.button("Approve & publish", key=f"approve-{row['id']}", type="primary"):
            try:
                platform_post_id = approve_and_publish(int(row["id"]))
                st.success(f"Published - id {platform_post_id}")
                st.rerun()
            except Exception as e:
                st.error(f"Failed to publish: {e}")
        if col2.button("Reject", key=f"reject-{row['id']}"):
            reject(int(row["id"]))
            st.rerun()

st.header("Engagement summary")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Published posts", len(published))
c2.metric("Total impressions", int(published["impressions"].sum()))
c3.metric("Total clicks", int(published["clicks"].sum()))
avg_er = published["engagement_rate"].mean() if len(published) else 0.0
c4.metric("Avg engagement rate", f"{avg_er:.2f}%")

col_a, col_b = st.columns(2)
with col_a:
    by_platform = published.groupby("platform")[["impressions", "clicks"]].sum().reset_index()
    if len(by_platform):
        st.plotly_chart(
            px.bar(by_platform, x="platform", y=["impressions", "clicks"], barmode="group",
                   title="Impressions & clicks by platform"),
            use_container_width=True,
        )
with col_b:
    by_book = published.groupby("book")[["engagement_rate"]].mean().reset_index()
    if len(by_book):
        st.plotly_chart(
            px.bar(by_book, x="book", y="engagement_rate", title="Avg engagement rate by book"),
            use_container_width=True,
        )

st.header("Top posts")
top = published.sort_values("engagement_rate", ascending=False).head(10)
if len(top) == 0:
    st.caption("No published posts yet for this filter.")
for _, row in top.iterrows():
    label = f"#{row['id']} · {row['platform']} · {row['book']} · {row['engagement_rate']}% engagement"
    with st.expander(label):
        st.write(row["body"])
        st.caption(f"CTA: {row['cta_link']}")
        st.write(
            f"Impressions: {row['impressions']} | Likes: {row['likes']} | "
            f"Comments: {row['comments']} | Shares: {row['shares']} | Clicks: {row['clicks']}"
        )
        chunk_ids = [int(x) for x in row["source_chunk_ids"].split(",") if x.strip().isdigit()]
        chunks = db.get_chunks_by_ids(chunk_ids) if chunk_ids else []
        if chunks:
            st.markdown("**Source passage (traceability):**")
            for c in chunks:
                st.write(f"> {c['text']}")

st.header("Recent posts")
st.dataframe(
    filtered[["id", "book", "platform", "status", "generated_at", "impressions", "engagement_rate"]]
    .sort_values("generated_at", ascending=False),
    use_container_width=True,
    hide_index=True,
)

st.header("System health (cron runs)")
if cycle_runs:
    health_df = pd.DataFrame(cycle_runs)
    st.dataframe(
        health_df[["run_at", "books_processed", "posts_generated", "posts_published", "errors"]],
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("No cycle runs logged yet - run `python -m pipeline.run_cycle`.")
