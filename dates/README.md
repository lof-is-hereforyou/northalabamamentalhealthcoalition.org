# Dates ahead

Each `.txt` file in this folder is one date in the **Dates ahead** part of the
[systems pages](https://northalabamamentalhealthcoalition.org/systems/). One file can show on several pages. The dates are written into
the pages every time the site is published. Everything here runs in GitHub, for free, with no AI.

## What happens by itself

- **Every night** the site is published again. A date shows through its own day and is gone the day after.
- **Every morning** GitHub looks for dates that have passed. For each one it opens an issue, which emails the person named in
  [`.github/CODEOWNERS`](../.github/CODEOWNERS). The issue says what to look up. Each date is asked about once.
- **On the 5th of each month** the [monthly review](../source-check/README.md) lists the dates still ahead and where to look for new ones.

**New dates have to be added by a person.** Nothing finds them automatically.

## Change, add or remove a date

Open the file here on GitHub, press the pencil, edit, and commit. To add a date, copy an existing file under a new name that ends in
`.txt`. To remove one, delete its file. The pages update within a few minutes.

```
Name: Legislature's regular session opens      used in the emails, not on the pages
Date: 2027-02-02
Systems: Workforce; Courts, police and jails   the pages it shows on, or All
Source: Alabama Legislature https://beta.alaleg.gov/
When it passes: Add the last day of the session.

The Legislature's regular session opens.

For Workforce: Provider rates for the next fiscal year are decided in this session.
For Courts, police and jails: Funding for specialty courts is decided in this session.
```

(The notes on the right are only for this example.)

- **Words.** The first part shows on every page listed. A line that starts with `For`, a system name and a colon adds words on that
  page only. Leave those lines out if every page says the same.
- **No exact day.** Add a line such as `Shown as: October 2027`. The page shows those words. `Date` is still needed: use the first day
  of the period, or the last day it should show.
- **Source.** The name to show, a space, and the address. Repeat the line for a second source.
- **When it passes.** A note to whoever gets the email: what to look up. You can leave it out.
- **System names** must be exactly as on the systems page, with a semicolon between them.

If a file has a mistake, the site is not published, GitHub emails you which file and what is wrong, and the live site stays as it was.

Edit the dates here and not in the Sitebuilder or in the page files, where the next publishing would replace your change.

## Hand it over

Give the new person write access, and put their GitHub username on the `/dates/` line in `.github/CODEOWNERS`.

## For a developer

Python 3.9 or newer, nothing to install.

```bash
python3 dates/tools/build_dates.py --check         # check the files
python3 dates/tools/build_dates.py                 # write the dates into the pages in systems/ to preview them
python3 dates/tools/check_dates.py --dry-run       # the issue for dates that have passed; opens nothing
python3 -m unittest discover -s dates/tools        # tests, no network
```

The copy inside `systems/*.html` can be older than the public page. That is normal.
