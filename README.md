# northalabamamentalhealthcoalition.org

The North Alabama Mental Health Coalition website. Plain HTML and CSS, no build
step, published with GitHub Pages. Same conventions as littleorangefish.org:
the crisis bar, header and footer are repeated on every page, so change one,
change them all. Links between pages are relative, so the site works both at
its github.io preview address and at the real domain.

Moved from GoDaddy Website Builder in December 2026.

## Editing: NAMHC Sitebuilder

Double-click `edit.command` on the Mac. It opens http://localhost:8020 (the LOF
Sitebuilder uses 8010, so both can run at once). Click text to edit it, click a
picture to replace it, then **Publish to staging** (saves a version and pushes
the `staging` branch; the public site does not change) and **Go live** (copies
staging to `main`, which GitHub Pages publishes within a minute or two).
`python3 _editor/editor.py --check` runs the same checks from the command line.

The Sitebuilder is a copy of the one in the littleorangefish.org repo
(`_editor/`). A fix to one usually belongs in both.

Branches: `staging` = work in progress, `main` = live. Pages source is
"GitHub Actions" (`.github/workflows/pages.yml`), which leaves `_editor/`,
`edit.command` and `*.md` out of the public upload.

## Layout

| Path | Page |
|---|---|
| `index.html` | Home |
| `about/` | About, history, impact |
| `stay-informed/` | Meeting details and the minutes list (one `<li>` per meeting) |
| `stay-informed/search/` | Minutes search (`explorer.js` + `minutes.json`) |
| `resources/` | Crisis lines, partner logos, resource and meeting materials |
| `calendar/` | Google Calendar embed (calendars live in the coalition's Google account) |
| `get-involved/` | Meeting details, video, survey link, contact |
| `gap-survey/` | Gap Identification Survey (Google Form embed) |
| `files/minutes/` | Minutes PDFs, named `YYYY-MM-DD-namhc-minutes.pdf` |
| `files/materials/` | Presentations, handouts and resource guides |
| `assets/` | `site.css`, logo, partner logos |
| `get-involved-1/`, `archive-1/`, `actions/` | Redirects from the old GoDaddy addresses |

## Monthly update

1. Add the PDF as `files/minutes/YYYY-MM-DD-namhc-minutes.pdf` (copy it into
   the folder in Finder).
2. In `stay-informed/index.html`, add a line at the top of that year's list
   (ask Claude, or copy the line above and change the date in the Sitebuilder).
3. Any presentations go in `files/materials/` with a line under
   "Meeting and presentation materials" in `resources/index.html`.
4. Minutes search: rebuild `minutes.json` with the Little Orange Fish site's
   `_editor/tools/build_minutes.py`, copy it to `stay-informed/search/minutes.json`,
   and change each `"pdf"` to `../../files/minutes/<date>-namhc-minutes.pdf`.

Calendar events are added in Google Calendar as before; the page picks them up.

## Rules

- Public repository: never commit rosters, sign-in sheets, emails or phone
  numbers of members. Those stay in the restricted shared drive.
- Coalition text frames Little Orange Fish as the host and facilitator, not the
  author of the coalition's positions.
- External links open in a new tab (`target="_blank" rel="noopener"`); every
  image has `alt`, `width` and `height`.
- Items marked `class="todo"` / `data-verify` are waiting on a decision.

## Going live (custom domain)

Do not add a `CNAME` file until the DNS switch: with a custom domain set, the
github.io preview redirects to a domain that does not point here yet.
At the switch: Settings → Pages → Custom domain `northalabamamentalhealthcoalition.org`,
then at GoDaddy DNS point the apex A records to 185.199.108.153, .109.153,
.110.153, .111.153 and `www` (CNAME) to `lof-is-hereforyou.github.io`. Leave any
mail records alone. Then tick "Enforce HTTPS".

## Image credits

- `assets/img/hero-people.jpg` (home page background): photo by Small Group
  Network on Unsplash, https://unsplash.com/photos/bxiOjnbjRM0, Unsplash License
  (free to use, credit appreciated, not required).
- `assets/img/bg-*.jpg` (faint page-title backgrounds, one per page), all Unsplash License: Stay Informed by Christina @ wocintechchat.com M
  (unsplash.com/photos/jzonFmreWok); Minutes search by Antenna
  (unsplash.com/photos/cw-cj_nFa14); Resources by Dorota Trzaska
  (unsplash.com/photos/1tAtO-9HYNM); Calendar by Brock DuPont
  (unsplash.com/photos/-U_5mtNdPtA); Get Involved by Hannah Busing
  (unsplash.com/photos/Zyx1bK9mqmA); Gap survey by The Climate Reality Project
  (unsplash.com/photos/Hb6uWq0i4MI); About by Dylan Gillis
  (unsplash.com/photos/KdeqA3aTnBY). To add one to a new page, add
  `photo-bg bg-<name>` to its `page-title` section and a `.bg-<name>` rule in
  site.css.
- NAMHC logo and partner logos: the coalition's own and its partners'.
- The stock photos on the old GoDaddy site were licensed for GoDaddy sites only
  and were not copied.
