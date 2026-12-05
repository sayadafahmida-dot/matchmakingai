# Matchmaking Decisions · PBL #2

A Streamlit dashboard and data-analysis agent for a matchmaking CEO. The dashboard shows courtship and acquisition patterns from a synthetic classroom workbook. OpenAI can choose a local analysis from a question. SQLite calculates the results and the app shows the group sizes, interpretation, and data limits.

## Deploy from GitHub

1. Create a private GitHub repository called `pbl2-matchmaking`. Upload the extracted project files and folders, including `data/`, with `app.py` and `requirements.txt` at the top level. Commit the upload. [GitHub upload instructions](https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository)
2. Open [Streamlit Community Cloud](https://share.streamlit.io/), connect your GitHub account, and choose **Create app** → **Yup, I have an app**. Select your repository, its branch (usually `main`), and `app.py` as the main file. Choose Python 3.12 if prompted, then select **Deploy**. [Streamlit deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
3. Open the generated `streamlit.app` address and check the dashboard and both example questions. For a private app, grant your professor viewer access in Streamlit before sharing the app link. [Streamlit sharing instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)

If Streamlit cannot see your private repository, open your workspace **Settings** → **Linked accounts** and connect private repository access under **Source control**. [GitHub connection instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/connect-your-github-account#optional-add-access-to-private-repositories)

### Use the live agent privately

The dashboard and the two example buttons work in demo mode without an OpenAI key. To test live questions, use the **OpenAI API setup** panel on your own deployment. You can also set `OPENAI_API_KEY` in **Advanced settings** → **Secrets** to enable the live agent for invited viewers on a private deployment. Keep the key out of files, commits, screenshots, and emails. [Streamlit secrets instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)

## Run on Windows

Install [Python 3.12 for Windows](https://www.python.org/downloads/windows/) and double-click `START_PBL2.cmd` from the extracted project folder. The launcher installs packages and opens the app in a browser. For terminal setup from the project folder:

```powershell
py -3.12 -m venv .venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m streamlit run app.py
```

## CEO questions

Set the age filter to **All couples** for the figures below.

1. **Matching.** Before we invest in a 12-month coaching program, what do the success rates across different courtship lengths tell us about whether it’s worth testing? The workbook shows 0 of 348 couples marked successful under six months, and 610 of 653 at 18 months or longer. A controlled pilot could test the effect of coaching.
2. **Recruitment.** Before we spend money recruiting professional women who earn at least ₩60 million a year, how big is that group in our dataset, and how do its outcomes compare with women in the same jobs who earn less? The group accounts for 446 of 848 couples in the five selected occupations. Its observed success rate is 44.2%, compared with 55.7% for the 402 couples below the income cutoff.

## Data and files

- `app.py` renders the dashboard, question interface, and pilot example.
- `agent.py` uses OpenAI to choose an analysis when a key is available.
- `analytics.py` builds linked Members, Matches, and Outcomes tables, then calculates counts and observed success rates from `data/Marriage_Data.xlsx`.
- The workbook is synthetic classroom data about couples who married and has no documented outcome follow-up window. `data/pilot_example.csv` illustrates six additional hypothetical records in the **Pilot design** tab.
