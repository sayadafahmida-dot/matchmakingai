"""Load the course data and run the CEO dashboard's named SQL analyses."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from openpyxl import load_workbook


DATA = Path(__file__).parent / "data" / "Marriage_Data.xlsx"
COHORTS = {
    "All couples": (0, 130),
    "35 or younger": (0, 35),
    "36–39": (36, 39),
    "40 or older": (40, 130),
}
PROFESSIONS = ("Doctor", "Lawyer", "Professor", "Engineer", "Pharmacist")
SOURCE_LIMIT = (
    "The workbook is synthetic classroom data. It covers couples who married. "
    "The outcome has no documented measurement date or follow-up rule."
)
METHOD = "Observed success rate = couples flagged Success = 1 ÷ couples with an outcome in that group."


@dataclass(frozen=True)
class Plan:
    analysis: str
    months: int | None = None
    income_million: int | None = None
    missing: str = ""


MATCH_QUESTION = 'Before we invest in a 12-month coaching program, what do the success rates across different courtship lengths tell us about whether it’s worth testing?'
ACQUIRE_QUESTION = 'Before we spend money recruiting professional women who earn at least ₩60 million a year, how big is that group in our dataset, and how do its outcomes compare with women in the same jobs who earn less?'
EXAMPLES = {
    MATCH_QUESTION: Plan("courtship"),
    ACQUIRE_QUESTION: Plan("acquisition", income_million=60),
}


def database_snapshot(path=DATA):
    """Build the Members → Matches → Outcomes structure proposed in PBL #1."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook["Data"].values
        index = {name: i for i, name in enumerate(next(rows))}
        fields = ("AgeM", "IncomeM", "JobM", "AgeF", "IncomeF", "JobF", "DateMth", "Success")
        positions = [index[field] for field in fields]
        members, matches, outcomes = [], [], []
        for row in rows:
            if all(value is None for value in row):
                continue
            age_m, income_m, job_m, age_f, income_f, job_f, months, success = (
                row[i] for i in positions
            )
            match_id = len(matches) + 1
            groom_id, bride_id = (2 * match_id - 1, 2 * match_id)
            members.extend(((groom_id, age_m, income_m, job_m), (bride_id, age_f, income_f, job_f)))
            matches.append((match_id, groom_id, bride_id, months))
            outcomes.append((match_id, success))
    finally:
        workbook.close()

    with closing(sqlite3.connect(":memory:")) as conn, conn:
        conn.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE Members (
                member_id INTEGER PRIMARY KEY, age INTEGER NOT NULL,
                income_krw INTEGER NOT NULL, occupation TEXT NOT NULL
            );
            CREATE TABLE Matches (
                match_id INTEGER PRIMARY KEY, groom_id INTEGER REFERENCES Members(member_id),
                bride_id INTEGER REFERENCES Members(member_id), months REAL NOT NULL CHECK(months >= 0)
            );
            CREATE TABLE Outcomes (
                match_id INTEGER PRIMARY KEY REFERENCES Matches(match_id),
                success INTEGER NOT NULL CHECK(success IN (0, 1))
            );
            CREATE VIEW Couples AS
            SELECT groom.age AS groom_age, bride.income_krw AS bride_income,
                   bride.occupation AS bride_job, ma.months, o.success
            FROM Matches AS ma
            JOIN Members AS groom ON groom.member_id = ma.groom_id
            JOIN Members AS bride ON bride.member_id = ma.bride_id
            JOIN Outcomes AS o ON o.match_id = ma.match_id;
        """)
        conn.executemany("INSERT INTO Members VALUES (?, ?, ?, ?)", members)
        conn.executemany("INSERT INTO Matches VALUES (?, ?, ?, ?)", matches)
        conn.executemany("INSERT INTO Outcomes VALUES (?, ?)", outcomes)
        conn.commit()
        return conn.serialize()


def connect(snapshot):
    conn = sqlite3.connect(":memory:")
    conn.deserialize(snapshot)
    conn.execute("PRAGMA query_only = ON")
    return conn


def grouped_rates(conn, groups, cohort, extra_where="", extra_parameters=()):
    # Parameters from questions are bound to fixed SQL. The CASE expressions come from this module.
    expression, parameters, labels = groups
    data = conn.execute(f"""
        SELECT {expression} AS bucket, COUNT(*) AS couples, SUM(success) AS successes
        FROM Couples
        WHERE groom_age BETWEEN ? AND ? {extra_where}
        GROUP BY bucket
    """, (*parameters, *COHORTS[cohort], *extra_parameters))
    by_bucket = {bucket: (count, successes) for bucket, count, successes in data}
    rows = []
    for bucket, label in enumerate(labels):
        count, successes = by_bucket.get(bucket, (0, 0))
        rows.append({
            "Group": label, "Couples": count, "Successful": successes,
            "Rate": successes / count if count else None,
        })
    return rows


def courtship_rates(conn, cohort, months=None):
    if months is not None:
        groups = ("CASE WHEN months < ? THEN 0 ELSE 1 END", (months,),
                  (f"Under {months} months", f"{months}+ months"))
    else:
        groups = (
            "CASE WHEN months < 6 THEN 0 WHEN months < 12 THEN 1 WHEN months < 18 THEN 2 ELSE 3 END",
            (), ("Under 6 months", "6 to <12 months", "12 to <18 months", "18+ months"),
        )
    return grouped_rates(conn, groups, cohort)


def acquisition_rates(conn, cohort, income_million):
    groups = ("CASE WHEN bride_income < ? THEN 0 ELSE 1 END", (income_million * 1_000_000,),
              (f"Below ₩{income_million}m", f"₩{income_million}m or more"))
    roles = ", ".join("?" for _ in PROFESSIONS)
    return grouped_rates(conn, groups, cohort, f"AND bride_job IN ({roles})", PROFESSIONS)


def age_rates(conn, cohort):
    groups = ("CASE WHEN groom_age <= 35 THEN 0 WHEN groom_age <= 39 THEN 1 ELSE 2 END",
              (), tuple(COHORTS)[1:])
    return grouped_rates(conn, groups, cohort)


def dashboard(snapshot, cohort):
    with closing(connect(snapshot)) as conn:
        count, successes = conn.execute(
            "SELECT COUNT(*), SUM(success) FROM Couples WHERE groom_age BETWEEN ? AND ?",
            COHORTS[cohort],
        ).fetchone()
        durations = [row[0] for row in conn.execute(
            "SELECT months FROM Couples WHERE groom_age BETWEEN ? AND ?", COHORTS[cohort],
        )]
        roles = ", ".join("?" for _ in PROFESSIONS)
        tallies = dict(conn.execute(f"""
            SELECT bride_job, COUNT(*) FROM Couples
            WHERE groom_age BETWEEN ? AND ? AND bride_income >= ? AND bride_job IN ({roles})
            GROUP BY bride_job
        """, (*COHORTS[cohort], 60_000_000, *PROFESSIONS)))
        occupations = [{"Occupation": job, "Couples": tallies.get(job, 0)} for job in PROFESSIONS]
        return count, successes or 0, median(durations) if durations else None, courtship_rates(
            conn, cohort
        ), occupations


def rate_text(row):
    return f"{row['Rate']:.1%} ({row['Successful']:,}/{row['Couples']:,})"


def analyze(snapshot, plan, cohort):
    with closing(connect(snapshot)) as conn:
        if plan.analysis == "courtship":
            rows = courtship_rates(conn, cohort, plan.months)
            title = "Observed success by courtship length"
            action = "Test an opt-in coached track against the standard service, with consistent follow-up."
            limit = "Better-matched couples may choose to date longer. The workbook has no coaching assignment."
        elif plan.analysis == "acquisition":
            rows = acquisition_rates(conn, cohort, plan.income_million or 60)
            title = "Observed success by women's annual income"
            action = "Pilot an opt-in outreach campaign. Record preferred courtship length, conversion, and cost per signup before setting an acquisition budget."
            limit = (
                f"Roles used for this comparison are {', '.join(PROFESSIONS)}. The workbook has no marriage "
                "intent, preferred timeline, acquisition channel, conversion, fees, or cost."
            )
        elif plan.analysis == "age":
            rows = age_rates(conn, cohort)
            title = "Observed success by groom age at marriage"
            action = "Track the same outcome at a fixed follow-up date across age groups before changing services or eligibility."
            limit = "The course data have abrupt age cutoffs. These rates are a data-quality check."
        else:
            raise ValueError("Unsupported analysis")

    populated = [row for row in rows if row["Couples"]]
    if not populated:
        finding = "This filter has no records for the selected analysis."
        action = "Widen the dashboard filter to see the available classroom records."
    elif len(populated) == 1:
        row = populated[0]
        finding = f"{row['Group']} has {rate_text(row)}. The other groups are empty in this view."
    elif plan.analysis == "acquisition":
        lower, higher = rows
        share = higher["Couples"] / sum(row["Couples"] for row in rows)
        finding = (
            f"{higher['Couples']:,} couples ({share:.1%} within the selected occupations) meet the income cutoff. "
            f"Their observed rate is {rate_text(higher)}, versus {rate_text(lower)} below the cutoff."
        )
    else:
        first, last = populated[0], populated[-1]
        finding = f"{first['Group']} shows {rate_text(first)}. {last['Group']} shows {rate_text(last)}."

    if any(0 < row["Couples"] < 30 for row in rows):
        limit += " Read groups with fewer than 30 couples cautiously."
    return title, rows, finding, action, limit
