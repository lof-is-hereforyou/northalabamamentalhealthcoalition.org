# northalabamamentalhealthcoalition.org

The North Alabama Mental Health Coalition website. Plain HTML and CSS, no build
step, published with GitHub Pages. Same conventions as littleorangefish.org:
the crisis bar, header and footer are repeated on every page, so change one,
change them all. Links between pages are relative, so the site works both at
its github.io preview address and at the real domain.

Moved from GoDaddy Website Builder in December 2026.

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

1. Add the PDF as `files/minutes/YYYY-MM-DD-namhc-minutes.pdf`.
2. In `stay-informed/index.html`, add a line at the top of that year's list.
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
