<p align="center">
  <img src="assets/vch-agent-banner.png" alt="VCH-AGENT — Viral Content Hunter" width="100%">
</p>

<h1 align="center">VCH-AGENT</h1>

<p align="center">
  <strong>Viral Content Hunter</strong>
</p>

<p align="center">
  AI-powered content intelligence for creators, influencers, and celebrities.
</p>

---

## About

**VCH-AGENT** is an AI-powered system built to discover emerging content trends and identify opportunities before they reach peak attention.

Instead of simply asking **"What is trending now?"**, VCH-AGENT focuses on a more useful question:

> **"What could become popular next?"**

The idea is simple — collect early signals from social platforms, analyze their momentum, and turn them into useful insights for people who create content.

---

## 🎯 Built for Creators

VCH-AGENT is designed with **influencers, celebrities, content creators, YouTubers, social-media managers, and personal brands** in mind.

It can help creators:

- Discover emerging topics
- Identify rising conversations
- Understand audience interest
- Find content opportunities early
- Compare trend momentum
- Decide what to create next
- Act before a trend becomes saturated

The goal is not to tell creators what is already viral.

**The goal is to help them find what might be viral next.**

---

## How It Works

```mermaid
flowchart LR
    A["Social Platforms"] --> B["VCH-AGENT"]
    B --> C["Trend Detection"]
    C --> D["AI Analysis"]
    D --> E["Virality Prediction"]
    E --> F["Creator Insight"]
```

VCH-AGENT collects content signals, analyzes their growth and engagement patterns, and produces intelligence that can help creators make better content decisions.

---

## Current Platform Focus

### 🔴 Reddit

Reddit provides valuable signals from communities and discussions, helping identify topics that are beginning to gain attention.

### ▶️ YouTube

YouTube provides content and engagement signals that can help identify rising topics and audience interests.

### 📸 Instagram & 📘 Facebook

Instagram and Facebook are part of the broader multi-platform vision of VCH-AGENT and can be integrated as the platform develops.

---

## Core Capabilities

### 🔍 Trend Detection

Identify topics and discussions that are showing signs of increasing attention.

### 📈 Momentum Analysis

Analyze engagement and growth signals to understand whether interest around a topic is accelerating.

### 🤖 AI Analysis

Use AI to analyze content and provide meaningful context around emerging trends.

### 🎯 Virality Prediction

Estimate the potential of emerging content based on available signals and patterns.

### ⏱️ Early Opportunity Detection

The long-term objective is to provide creators with an **early-mover advantage**, including a potential **72-hour opportunity window** for promising trends.

> The 72-hour concept is a project objective, not a guarantee that every prediction will be accurate.

---

## Example

A future VCH-AGENT insight could look like:

```text
🔥 TREND ALERT

Topic: Emerging Topic XYZ

Momentum: HIGH
Growth: ACCELERATING
Viral Potential: HIGH

Recommended Platforms:
YouTube + Instagram

Why:
Engagement around the topic is increasing rapidly
across multiple communities.

Creator Opportunity:
Create content around the topic before attention peaks.
```

---

## Project Structure

```text
VCH-AGENT/
│
├── assets/
│   └── vch-agent-banner.png
│
├── src/
│   └── vch/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── config.py
│       ├── database.py
│       ├── domain.py
│       ├── extractors.py
│       ├── local_llm.py
│       ├── reddit.py
│       ├── service.py
│       └── youtube.py
│
├── tests/
│   ├── test_cli.py
│   ├── test_feature_slice.py
│   ├── test_local_llm.py
│   ├── test_reddit.py
│   └── test_youtube.py
│
├── .env.example
├── .gitignore
├── ARCHITECTURE_AUDIT.md
├── pyproject.toml
└── README.md
```

---

## Tech Stack

- **Python**
- **Local LLM**
- **Reddit**
- **YouTube**
- **SQLite / Data Persistence**
- **Pytest**
- **Environment-based Configuration**

---

## Installation

Clone the repository:

```bash
git clone https://github.com/ajeem-suban/VCH-AGENT.git
cd VCH-AGENT
```

Create a virtual environment:

### Windows

```bash
python -m venv .venv
.venv\Scripts\activate
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the project:

```bash
pip install -e .
```

Configure your environment:

```text
.env.example → .env
```

Add the required API credentials and configuration values.

**Never commit your `.env` file or expose API keys.**

---

## Run

To view the available commands:

```bash
python -m vch --help
```

Run the application with:

```bash
python -m vch
```

## Optional dashboard

The command-line interface works without Gradio. To install the optional local
dashboard, install the UI extra in the same virtual environment:

```powershell
pip install -e ".[ui]"
vch-dashboard
```

The dashboard does not collect, scan, or run local inference at launch. Its
operation buttons explicitly invoke the existing CLI workflows using the same
`.env` configuration and SQLite database. It displays saved outcome coverage,
post and topic trend evidence, traceable report JSON, and safe operation errors.
Only one dashboard operation runs at a time to avoid competing SQLite writers.

---

## Testing

Run the test suite with:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests
```

---

## Vision

VCH-AGENT is being built toward a **creator decision-intelligence system** — a system that doesn't just show creators what people are talking about, but helps them understand **where attention is moving**.

The long-term vision is to combine signals from multiple platforms with AI and predictive analysis to help creators make faster and smarter content decisions.

---

## Author

**AJEEM SUBAN**

B.Tech — Artificial Intelligence & Data Science

AI/ML Developer & AI Systems Builder

---

<p align="center">
  <strong>VCH-AGENT</strong>
  <br>
  <em>Hunting Viral Content. Before It Happens.</em>
</p>
# Outcome measurement

Each `harvest` and `scan` run stores an immutable T0 metric snapshot alongside
the normalized content. T0 is observation time, not publication time. Review
coverage with:

```powershell
python -m vch outcomes status
python -m vch outcomes evaluate
```

Evaluation reports recorded coverage and outcomes only; it does not claim model
accuracy because VCH has no trained prediction model. Follow-up processing
supports 24-hour and 72-hour horizons. It uses the optional configured Reddit
PRAW client to refresh a stored submission by ID, recording score, comment
count, and upvote ratio at actual UTC observation time. Transient errors are
retryable; unavailable/deleted/private content is never treated as zero growth.
The public YouTube Atom feed cannot reliably refresh arbitrary videos, so those
outcomes are unavailable rather than fabricated.

## Trend intelligence

VCH records its own timestamped observations; Reddit and the public YouTube
Atom feed do not supply defensible historical engagement time series. A current
provider total is therefore stored as a new observation, never backfilled.

Run one collection cycle:

```powershell
python -m vch trends collect
```

For Windows Task Scheduler, create a task with a 12-hour trigger. Set
**Program/script** to the absolute path reported by
`(Get-Command python).Source`, set **Add arguments** to
`-m vch trends collect`, and set **Start in** to
`C:\Users\ajeem\VCH-AGENT`. Keep the project `.env` in that working directory
or configure equivalent environment variables in the task. VCH does not run a
background scheduler and cannot confirm that an external task executed.

Generate an evidence report from stored observations:

```powershell
python -m vch trends report --hours 48
python -m vch trends report --hours 48 --format json
```

Reports compare only same-post metrics with ordered timestamps. Topic evidence
is grouped by metric and includes the observed interval range; unlike metrics
are never combined into one increase claim. An increasing-activity conclusion
also requires the supporting posts to have the same observed interval. Percentage
change is omitted for a zero baseline. Topic grouping uses the existing
community/channel metadata and calls activity “increasing” only when at least
two independently comparable posts increase; otherwise it reports insufficient
evidence. Missed cycles and two-observation comparisons remain limitations.

## Dataset readiness

Slice 8 assembles reproducible examples from immutable T0 snapshots, semantic
feature records, and completed observed outcomes. It does not train, rank, or
claim the suitability of a prediction model. Rows are included only when the
selected feature extraction was available at or before the T0 observation and
the linked outcome observation is later. Pending, failed, unavailable, missing,
and incomparable records are excluded with explicit reasons rather than being
converted to zero labels.

```powershell
python -m vch dataset status --horizon 24
python -m vch dataset export --horizon 24 --format json
python -m vch dataset export --horizon 72 --format csv --output data/dataset-72h.csv
```

Exports use schema version `vch-dataset-v1`. JSON contains the status, rows,
timestamps, feature/snapshot references, source identity, and outcome growth.
CSV uses a stable flattened schema with `feature_*`, `baseline_*`, and
`growth_*` columns. Exports are deterministic for unchanged database records
and run entirely offline without loading the local LLM.
