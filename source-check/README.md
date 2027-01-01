# Monthly review and source check

The words and figures on the [systems pages](https://northalabamamentalhealthcoalition.org/systems/) are written by hand. Once a
month GitHub opens every source they link to, and opens one issue for the monthly review: look for new dates, check every page, and
look at the sources it lists. It uses fixed rules, with no AI. **It never changes a page.**

## What you get

On the 5th of each month GitHub opens one issue and assigns it to the person named in
[`.github/CODEOWNERS`](../.github/CODEOWNERS), which sends them an email. It comes every month, also when every source is fine.

| Part of the issue | What it means |
|---|---|
| The review | The steps to take each month, from [`monthly.md`](monthly.md), and the dates now on the pages. Edit that file to change the steps |
| New editions | A yearly report should have a new edition, or has one. It names the pages that use the old figures |
| Broken links | The source is gone, or its site has not answered for about a month |
| Changed sources | A figure we quote is no longer in the source, the text our words rest on has changed, or a PDF was replaced |
| To fix in yearly.txt | A line in that file has a mistake, or no page uses that report any more |
| Open by hand | In January and July: the sources that turn away automatic checks |

## What you do

1. Take the steps under **The review**. New dates go in [`dates/`](../dates/README.md). Then open each source in the list and compare it
   with the words shown under it.
2. If the page is wrong, correct it. A figure can appear in several places, and the issue lists them. "Systems map" means the list of
   connections in `systems/index.html`.
3. After you use a new edition, correct **We use**, **Find** and **Look from** in [`yearly.txt`](yearly.txt). If the report is not out
   yet, only move **Look from** to a later month.
4. Press **Close issue**.

Broken links and new editions come back next month until they are dealt with. A changed source is listed once.

## The list of yearly reports

[`yearly.txt`](yearly.txt) explains its own lines. To change it, open it on GitHub, press the pencil, edit and commit. **Look from** is
a best guess from when the last edition came out. To add a report, copy an entry and change it. To stop a reminder, delete the entry.

New links on the pages need no setup. The check finds them by itself.

## The citations list

One list of every statement on the systems pages with its source. GitHub makes it again a minute or two after each change to the pages.

- [`citations.csv`](https://github.com/lof-is-hereforyou/northalabamamentalhealthcoalition.org/blob/citations/citations.csv): what the
  pages say now. A statement with two sources has two rows. `NO SOURCE LINKED` marks a statement with no link beside it.
- [`citations-history.csv`](https://github.com/lof-is-hereforyou/northalabamamentalhealthcoalition.org/blob/citations/citations-history.csv):
  the same, plus everything removed or reworded since the first version, with the dates.

On either page, type in the search box above the table to filter it, or press the download button to open it in Excel or Google Sheets.
Do not edit these files, because the next run replaces them. Change the page instead.

`titles.json` gives the full title of a source. For a new source, add a line there. Without one the list shows only the short name.

## What it cannot do

- It cannot tell whether a change matters, or whether a new number means the same as the old one.
- Some sites turn away automatic checks. A broken link there is found only by hand.
- In a PDF it can only tell when a figure disappears or the text changes, not why.
- If a report gets a new web address, only `yearly.txt` brings it up.
- The Policy in effect list has its own weekly check. See [`policies/README.md`](../policies/README.md).
- It cannot find new dates, new programs or new policies that no page mentions yet. That is what the review is for.

## Run it now

**Actions → Source check → Run workflow.** Tick **Trial run** to see the result on that page without opening an issue.

## Hand it over

Give the new person write access, and put their GitHub username on the `/source-check/` line in `.github/CODEOWNERS`.

## For a developer

Python 3.9 or newer, nothing to install (`pdftotext` lets it read PDFs). It uses `policies/tools/check.py` to read web pages.

```bash
python3 source-check/tools/source_check.py --list      # read the pages and yearly.txt; opens no sites
python3 source-check/tools/source_check.py --dry-run   # the whole check, printed; saves nothing
python3 source-check/tools/citations.py FOLDER         # make the citations list from the git history
python3 -m unittest discover -s source-check/tools     # tests, no network
```

The `source-checks` branch holds what each source said last time (`memory.json`). Deleting it makes the next run start fresh.
Each run also lists figures it could not find in the sources beside them. Many of those are sums, rounded, or inside a chart.
