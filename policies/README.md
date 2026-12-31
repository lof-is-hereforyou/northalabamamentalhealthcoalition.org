# Policy in effect

Each `.txt` file in this folder is one entry in the **Policy in effect** list on the
[systems page](https://northalabamamentalhealthcoalition.org/systems/#in-effect). The list is written into the page every time
the site is published. Everything here runs in GitHub, for free, with no AI and no accounts beyond GitHub.

## What happens by itself

**Every Monday morning** GitHub checks the list and opens a pull request (a proposed change) for each thing that needs a person:

| Title starts with | Why |
|---|---|
| Ends … | The entry's end date is 45 days away or less |
| Ended … | The end date has passed. Merging takes the entry off the page |
| Source changed | The wording of the linked page or PDF is different from last time. The pull request shows what changed |
| Source not found | The link is broken |
| New law may change | A new Alabama law names a Code section listed in the entry |
| New law, New final rule | The daily [policy feed](https://github.com/lof-is-hereforyou/policy-watch) has a newly enacted bill or a final federal rule |
| Check by hand | A source that cannot be read automatically was last looked at over 90 days ago, or any entry over a year ago |

**Every day** the site is published again, so "Starts January 1" becomes "January 1" on that day, and an entry whose end date has
passed says that it is being checked.

**Nothing else changes on the public page until a person merges a pull request.**

## What you do

GitHub emails the person named in [`.github/CODEOWNERS`](../.github/CODEOWNERS). Open the pull request and choose one:

- **It is right:** press **Merge pull request**. The page updates within a few minutes.
- **It needs a change:** open **Files changed**, press **…** beside the file, choose **Edit file**, make the change, and commit to
  the same branch. Wait for the green check mark, then merge.
- **You do not want it:** press **Close pull request**. The same question will not come back.

For a new law or rule, replace each `FILL IN` with your own words. An entry that still says `FILL IN` stays off the page.

## Change, add or remove an entry yourself

Open the file here on GitHub, press the pencil, edit, and commit. To add one, copy an existing file. The number at the start of the
file name sets its place in the list.

```
Name: Hunter v. Boswell consent decree
Level: Federal                              State or Federal
Type: Court order                           Law, Rule, Budget, Medicaid approval, Court order or Court decision
In effect since: January 25, 2018           any words
Ends: 2027-01-31                            only if it has an end date
Link: https://clearinghouse.net/case/18304/
Systems: Crisis and acute care; Courts, police and jails
Last checked: 2026-12-30                    the day a person last compared it with its source
On the page: yes                            no hides it and keeps the file

The summary, in one to three sentences, after an empty line.
```

(The notes on the right are only for this example.) Two more lines can be added:

- `Starts: 2027-01-01`, instead of `In effect since`, for something that has not started yet.
- `Code sections: 22-52-91, 22-51-*` for Alabama laws. `*` stands for the rest of a chapter.

Use the system names exactly as they appear on the systems page, with a semicolon between them. If a file has a mistake, the site
is not published, GitHub emails you which file and what is wrong, and the live site stays as it was.

Edit the list here and not in the Sitebuilder, which leaves this part of the page alone.

## What it cannot do

- Some sites turn away automatic checks, among them Justia, which most of the state laws link to. Those entries come up under
  "Check by hand". Each run lists them: **Actions → Policy list check → the latest run**.
- Court orders have no feed, so a new court case will not be found.
- A new Alabama law is matched to an entry only if its title or description names the Code section.
- The feed picks bills and rules by keyword. It will offer some that do not belong and can miss some that do.
- It can tell that something changed, not whether the change matters.

## Set up once

**Settings → Actions → General → Workflow permissions:** tick **Allow GitHub Actions to create and approve pull requests**. If the
box is grey, tick it first in the organization's settings, in the same place. Without it, the check opens issues instead, each with
a link that makes the pull request.

To check right away: **Actions → Policy list check → Run workflow**.

## Hand it over

1. Give the new person write access to this repository and to `policy-watch`.
2. Put their GitHub username in `.github/CODEOWNERS`.

## For a developer

Python 3.9 or newer, nothing to install (`pdftotext` lets the check show what changed in a PDF).

```bash
python3 policies/tools/build.py --check              # check the files
python3 policies/tools/build.py                      # write the list into systems/index.html to preview it
python3 policies/tools/check.py --dry-run            # what the weekly check would find; changes nothing
python3 -m unittest discover -s policies/tools       # tests, no network
```

The `policy-checks` branch holds what each source said last time (`memory.json`). Deleting that branch makes the next run start
fresh: it remembers the sources as they are that day and reports changes from then on.
