from html import escape
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from agent import DEFAULT_MODEL, AgentError, route_question
from analytics import (
    ACQUIRE_QUESTION,
    COHORTS,
    DATA,
    EXAMPLES,
    MATCH_QUESTION,
    METHOD,
    SOURCE_LIMIT,
    analyze,
    dashboard,
    database_snapshot,
)


st.set_page_config(page_title="Matchmaking Decisions", page_icon="📊", layout="wide")

st.html("""
<style>
[data-testid="stAppViewBlockContainer"] { max-width: 1290px; padding-top: 2.7rem; }
[data-testid="stSidebar"] { border-right: 1px solid #dce5f3; }
div[data-testid="stVerticalBlock"] {gap: .8rem;}
.hero {background: #142745; color: #fff; border-radius: 17px; padding: 22px 30px 24px;
       box-shadow: 0 5px 18px #14274513;}
.hero .eyebrow {font-size: .75rem; font-weight: 750; letter-spacing: .11em; color: #8ee8d6;}
.hero h1 {font-size: clamp(2rem, 4.5vw, 2.9rem); line-height: 1.1; margin: 8px 0 4px; padding: 0;
          color: #fff; font-weight: 750; letter-spacing: -.04em;}
.hero p {color: #d8e5f4; margin: 5px 0 0; font-size: .98rem;}
.kpis {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 13px;}
.kpi {background: #fff; border: 1px solid #dbe5f3; border-radius: 13px; padding: 13px 16px;}
.kpi b {display: block; color: #253d61; font-size: .82rem; font-weight: 650;}
.kpi strong {display: block; color: #12274a; font-size: 1.9rem; line-height: 1.15; margin: 4px 0;
             font-variant-numeric: tabular-nums; letter-spacing: -.04em;}
.kpi small {display: block; color: #455c78; font-size: .76rem;}
.finding {padding: 11px 14px; border: 1px solid #c7daf7; border-left: 4px solid #215ccc;
          border-radius: 8px; background: #eaf2ff; color: #142745;}
[data-testid="stVerticalBlockBorderWrapper"] {background: #fff;}
@media(max-width: 720px) {.kpis {grid-template-columns: repeat(2, minmax(0, 1fr));}
                          .hero {padding: 18px 20px;}}
</style>
""")


@st.cache_data(show_spinner=False)
def load_snapshot(path, revised_at):
    return database_snapshot(path)


def render_cards(cards):
    content = "".join(
        f'<div class="kpi"><b>{escape(label)}</b><strong>{escape(value)}</strong>'
        f'<small>{escape(note)}</small></div>'
        for label, value, note in cards
    )
    st.html(f'<div class="kpis">{content}</div>')


def bar_chart(rows, category, metric, color):
    data = pd.DataFrame(rows).dropna(subset=[metric])
    order = [row[category] for row in rows]
    is_rate = metric == "Rate"
    if is_rate:
        x = alt.X("Rate:Q", title=None, scale=alt.Scale(domain=[0, 1.12]), axis=alt.Axis(format=".0%", values=[0, .25, .5, .75, 1]))
        tooltip = [alt.Tooltip(f"{category}:N"), alt.Tooltip("Couples:Q", format=","),
                   alt.Tooltip("Successful:Q", format=","), alt.Tooltip("Rate:Q", format=".1%")]
    else:
        upper = max(1, int(data[metric].max())) * 1.23
        x = alt.X(f"{metric}:Q", title=None, scale=alt.Scale(domain=[0, upper]), axis=alt.Axis(tickCount=5, format="d"))
        tooltip = [alt.Tooltip(f"{category}:N"), alt.Tooltip("Couples:Q", format=",")]
    base = alt.Chart(data).encode(x=x, y=alt.Y(f"{category}:N", title=None, sort=order), tooltip=tooltip)
    bars = base.mark_bar(size=22, color=color, cornerRadiusEnd=4)
    labels = base.mark_text(align="left", dx=6, color="#233652", fontWeight=600).encode(
        text=alt.Text(f"{metric}:Q", format=".1%" if is_rate else ",d")
    )
    return (bars + labels).properties(height=184).configure_view(stroke=None).configure_axis(
        gridColor="#e5ebf5", labelColor="#354d6d", labelFontSize=12, domain=False, tickSize=0,
        labelPadding=7,
    )


def overview(snapshot, cohort):
    count, successes, months, courtship, occupations = dashboard(snapshot, cohort)
    render_cards([
        ("Couples in view", f"{count:,}", "One row per marriage"),
        ("Flagged successful", f"{successes:,}", "Success = 1"),
        ("Observed success", f"{successes / count:.1%}" if count else "—", "Successful ÷ couples in view"),
        ("Median courtship", f"{months:g} mo" if months is not None else "—", "Time before marriage"),
    ])
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.subheader("Courtship & success")
            st.caption("Share flagged successful by dating duration")
            if count:
                st.altair_chart(bar_chart(courtship, "Group", "Rate", "#2B60CC"), theme=None, width="stretch")
                st.caption(" · ".join(f"{row['Couples']:,}" for row in courtship) + " couples per group, top to bottom")
            else:
                st.info("This age group has no couples in the workbook.")
    with right:
        with st.container(border=True):
            st.subheader("Acquisition segment")
            st.caption("Women in five selected roles earning ₩60m or more per year")
            st.altair_chart(bar_chart(occupations, "Occupation", "Couples", "#168875"), theme=None, width="stretch")
            st.caption(f"{sum(row['Couples'] for row in occupations):,} couples with a woman meeting the proxy")
    st.caption(SOURCE_LIMIT)


def render_answer(snapshot, question, plan, cohort, mode):
    st.markdown("#### " + escape(question))
    st.caption(f"{mode}  ·  Data source: Marriage_Data.xlsx  ·  Groom age: {cohort}")
    if plan.analysis == "unavailable":
        st.warning(plan.missing or "The workbook cannot support this question with the available analyses.")
        st.caption(SOURCE_LIMIT)
        return

    title, rows, finding, action, limitation = analyze(snapshot, plan, cohort)
    st.markdown(f"**{title}**")
    st.html(f'<div class="finding">{escape(finding)}</div>')
    table = pd.DataFrame(rows).rename(columns={"Rate": "Observed success"})
    table["Observed success"] = [f"{row['Rate']:.1%}" if row["Rate"] is not None else "—" for row in rows]
    st.dataframe(table, hide_index=True, width="stretch", height="content")
    st.markdown(f"**Business action**  \n{action}")
    st.markdown(f"**Evidence limit**  \n{limitation}")
    st.caption(METHOD + " " + SOURCE_LIMIT)


def question_tab(snapshot, cohort, key, model):
    st.subheader("Ask the CEO agent")
    st.caption(f"OpenAI routing enabled · {model}" if key else "Local demo · Add your class API key in the sidebar to ask in your own words.")
    left, right = st.columns(2)
    chosen = None
    if left.button("Try matching question", width="stretch"):
        chosen = MATCH_QUESTION
    if right.button("Try acquisition question", width="stretch"):
        chosen = ACQUIRE_QUESTION

    entered = st.chat_input("Ask about courtship, acquisition or age", max_chars=400, disabled=not key)
    question = (entered or chosen or "").strip()
    if question:
        st.session_state.pop("answer", None)
        if key:
            try:
                with st.spinner("Choosing a data analysis…"):
                    plan = route_question(question, key, model)
            except AgentError as exc:
                st.error(str(exc))
            else:
                st.session_state.answer = (question, plan, "OpenAI → local SQLite")
        else:
            st.session_state.answer = (question, EXAMPLES[question], "Local demo → local SQLite")

    if "answer" in st.session_state:
        question, plan, mode = st.session_state.answer
        render_answer(snapshot, question, plan, cohort, mode)


def pilot_tab():
    st.subheader("Coached-track pilot design")
    st.warning("Illustrative sample · Six invented records illustrate the PBL #1 queries. They are separate from all dashboard and agent statistics.")
    st.markdown(
        "Assign eligible volunteers to the standard or coached track. Record each introduction, "
        "including declines, and follow up at a consistent time. For the example below, success "
        "means still married with satisfaction of at least 7/10 at the 12-month post-wedding check. "
        "For the live pilot, also report missing follow-ups and track introductions that never reach marriage."
    )
    sample = pd.read_csv(Path(__file__).parent / "data" / "pilot_example.csv")
    sample["Success"] = (sample["Still married"].eq(1) & sample["Satisfaction"].ge(7)).astype(int)
    st.dataframe(sample, hide_index=True, width="stretch", height="content")
    st.caption("Fields to collect in the real system include track, follow-up date, satisfaction, and reasons for declines.")


st.html('''<header class="hero">
<div class="eyebrow">CEO DASHBOARD &amp; DATA AGENT · PBL #2</div>
<h1>Matchmaking decisions</h1>
<p>Explore courtship outcomes and evaluate who to invite into a pilot.</p>
</header>''')

with st.sidebar:
    st.header("Data scope")
    cohort = st.selectbox("Groom age at marriage", tuple(COHORTS))
    st.caption("Applies to the dashboard and CEO agent.")
    st.divider()
    st.markdown("**Classroom dataset**")
    st.caption("Marriage_Data.xlsx · Data sheet")
    with st.expander("OpenAI API setup"):
        typed_key = st.text_input("Class API key", type="password", placeholder="Paste your class key here")
        st.caption("Enter the key on your own computer. Keep this panel closed when taking screenshots.")

configured_key = os.environ.get("OPENAI_API_KEY", "")
try:
    configured_key = configured_key or st.secrets.get("OPENAI_API_KEY", "")
except FileNotFoundError:
    pass
key = (typed_key or configured_key).strip()
model = os.environ.get("OPENAI_MODEL", DEFAULT_MODEL)

try:
    db = load_snapshot(str(DATA), DATA.stat().st_mtime_ns)
except (OSError, KeyError, ValueError):
    st.error(f"Could not load the Data sheet. Check that the original workbook is at data/{DATA.name}.")
    st.stop()

dashboard_tab, ask_tab, design_tab = st.tabs(["Dashboard", "Ask the agent", "Pilot design"])
with dashboard_tab:
    overview(db, cohort)
with ask_tab:
    question_tab(db, cohort, key, model)
with design_tab:
    pilot_tab()
