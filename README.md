# Primary Birthday Report

Local Python tool that generates a birthday report for Primary children and their teachers using Leader and Clerk Resources (LCR) / Member Tools data.

**Unofficial tool — not endorsed by the Church.** Uses reverse-engineered internal LCR endpoints via [lcr-api-2](https://pypi.org/project/lcr-api-2/). Run locally only; do not upload membership data to cloud services.

## Prerequisites

- Python 3.10+
- Google Chrome (for Selenium login)
- LCR/Member Tools access as Primary presidency, secretary, or ward clerk

## Setup

```bash
cd primary-birthdays
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your Church Account credentials and ward unit number
```

Your ward unit number appears in parentheses on the LCR home page after your ward name.

## Usage

```bash
python main.py
```

Writes to `output/`:

- `primary-birthdays.csv` — spreadsheet-friendly
- `primary-birthdays.html` — printable report grouped by class and month

### Options

```bash
python main.py --month 3          # Only March birthdays
python main.py --org-name Primary # Primary organization name (default: Primary)
python main.py --output-dir ./output
```

### Next year's classes

In December, Primary class assignments in LCR still reflect the current year. To build next year's birthday report before those classes are rolled forward:

```bash
python main.py --next-year
```

That writes the same `output/primary-birthdays.csv` and `output/primary-birthdays.html` files, with children regrouped for the coming calendar year. Use another folder if you want to keep this year's report:

```bash
python main.py --next-year --output-dir output/next-year
```

`--year YYYY` projects a specific calendar year (for example `python main.py --year 2027`). With no `--next-year` or `--year` flag, the report uses each child's current LCR class, unchanged.

Classes follow the age the child **turns during the target year**. That matches how Primary advances in January, and it is more reliable than shifting class names — especially for nursery, which mixes ages:

| Age turned in the target year | Projected class |
| --- | --- |
| Under 3 | Nursery (stays) |
| 3 | Sunbeams |
| 4–7 | CTR 4 through CTR 7 |
| 8–11 | Valiant 8 through Valiant 11 |
| 12 or older | Omitted (leaves Primary) |

So the current Valiant 11 class (turning 12) drops off, Sunbeams become CTR 4, Valiant 10 becomes Valiant 11, and only the nursery children who turn 3 move into Sunbeams. A nursery child who turns 3 this December turns 4 during the next year, so they are projected to CTR 4, not Sunbeams. Younger nursery children stay in Nursery. Children who are not on a Primary class roll yet are not added.

The HTML heading includes the target year and states that the roster is a projection. Leader callings are copied as they are now; they are not advanced. On a projected report, **Age** is the age the child turns in the target year.

Class labels in LCR are recognized with small naming differences (`Sunbeam` or `Sunbeams`, `CTR-4`, `Valiant  10`). If a birthday cannot be read, the tool advances the current class one level instead. Nursery still stays in Nursery in that case, because those ages cannot be split without a birth date, and Valiant 11 / Valiant 12 are omitted.

## Report structure

1. **Primary children** — grouped by class (Nursery through Valiant 11), sorted by birthday within each class
2. **Primary teachers and other leaders** — sorted by birthday, with the current calling (not projected)

## Troubleshooting

- **Login fails / MFA**: Church Account 2FA may require a visible browser session. Try running with a non-headless Chrome (see lcr-api-2 docs) or update lcr-api-2.
- **ChromeDriver errors**: The tool auto-configures Chrome on macOS via Selenium Manager. If issues persist, set `CHROME_BIN` in `.env` (see `.env.example`). You do not need to install chromedriver manually on most Macs.
- **ChromeDriver errors (legacy)**: `rm -rf ~/.wdm/drivers/chromedriver` and reinstall, or set `CHROMEDRIVER_PATH`.
- **Empty Primary roster**: Confirm your calling grants Primary organization access in Member Tools.

## Verification

After generating a report, compare against Member Tools:

1. **Children** — LCR → Callings → Primary → select all classes; counts per class should match the HTML report.
2. **Teachers** — LCR → Members with Callings; filter to Primary teacher callings.
3. **Birthdates** — Spot-check a few names against the member list or birthday list report.

Run unit tests locally (no LCR credentials required):

```bash
python -m pytest tests/ -v
```


If automation breaks, export JSON from LCR in Chrome DevTools (Network tab) on the Primary Organization or Class Attendance pages and join with the Birthday List report manually.
