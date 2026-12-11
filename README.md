# BD Ventures — website

A Python (FastAPI) application with a PostgreSQL database on Supabase. It runs the public website and the team's admin panel.

**On the website**
- Property search with filters (area, type, price, bedrooms) and a full page for every property: photo gallery, floor plans, video, 3D tour, map, and online inspection booking.
- Prices in naira, US dollars or British pounds, switched by the visitor.
- A mortgage and payment-plan calculator (`/calculator`, and on every property page).
- Saved searches: visitors get an email when a new matching property is published.
- Completed projects and client testimonials on the homepage.
- **Chat**: visitors choose to chat with **BD Assistant** (AI: BD Ventures and real-estate questions, live prices from Nigeria Property Centre) or with **a human** (the BD Ventures team), and can switch at any time. The owner replies live from the admin panel. No sign-in: every conversation is saved and resumes when they come back.
- An enquiry form that emails the owner.

**In the admin panel (`/admin`)**
- Listings and their photos.
- Leads from every source, with a CSV export.
- Inspection bookings.
- Chats: an inbox of every visitor's conversation, with their name and contact.
- Projects, testimonials and email alerts.
- Live replies to website chats.
- Settings.

```
main.py              start here: python main.py
manage.py            maintenance commands (backups, database check, sample listings, SQLite import)
app/server.py        FastAPI app: middleware, static files, routers
app/pages.py         public pages: home, /properties, property pages, calculator, privacy, sitemap
app/admin.py         admin panel (/admin)
app/api.py           /api/chat, /api/enquiry, /api/bookings, /api/alerts
app/listings.py      search, prices, images, map and video embeds
app/bookings.py      inspection times, calendar invites, booking emails
app/alerts.py        saved-search email alerts (double opt-in, unsubscribe)
app/assistant.py     AI chat: system prompt, tools, OpenAI call
app/npc.py           reads prices and listings from nigeriapropertycentre.com
app/mailer.py        sends emails (SMTP)
app/fx.py            naira → USD/GBP exchange rates
app/media.py         resizes uploaded photos (3 WebP sizes, location data removed)
app/db.py            PostgreSQL (Supabase) connection and tables
app/importer.py      one-time copy of the old SQLite database into Postgres
app/chats.py         chat conversations (one row per message)
app/seed.py          the six sample listings added on first start
templates/           page templates (Jinja); templates/admin/ for the admin panel
public/assets/       CSS, JS, fonts, images, hero films
data/                database, uploaded photos, company.md (created on first start, except company.md)
deploy/              Nginx config, systemd service, backup and video scripts
.env.example         every setting, explained
```

## Run it on your computer

Needs Python 3.10 or newer. First time only, in the project folder:

```
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

Then, each time:

```
.venv\Scripts\activate
python main.py
```

Open <http://localhost:4200>. The terminal shows whether the database, AI chat and email are on.

### Database (Supabase)

The site keeps everything (listings, leads, bookings, chats, settings) in the Supabase Postgres database. Postgres lets many people write at the same moment: the owner replying while visitors chat, two people booking the same time slot (only one gets it).

**Connect it once:** the site signs in as its own database user, **`bdv_app`**, which can only reach the BD Ventures tables (schema `bdv`), never the other app's tables in the same project. Its password is already in `.env` (`SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD`), and `SUPABASE_DB_HOST` is this project's connection server (`aws-1-eu-west-1.pooler.supabase.com`).
1. Open `data/supabase-setup.sql` (made for you; it holds the same password, and `data/` is never committed).
2. Paste all of it into **Supabase → SQL Editor → New query** and click **Run**. It should say "Done: bdv_app is ready". Running it again is harmless; it also resets bdv_app's password to the one in the file.
3. Start the site.

To use a different password: change it in both `.env` and the file, and run the file again. Alternatively, set a full `DATABASE_URL`, which takes priority.

On the first start the site creates its tables in its own schema, **`bdv`**, so it never touches the other tables in that Supabase project. If `data/bd.sqlite3` (the old database) exists, everything in it is copied across once, automatically, keeping the same ids; the old file is left untouched as a backup. `python manage.py check` tests the connection and counts the rows.

Use the **Session pooler** (port 5432), not the Transaction pooler (port 6543). The `SUPABASE_*` keys in `.env` aren't needed by the site: it talks to the database directly.

**Speed:** put the server in (or near) the same region as the Supabase project. Each page runs a few database queries, so a server on another continent makes every page slower.

### Signing in to the admin panel

The admin panel has one password, set in `.env`:

```
ADMIN_PASSWORD=choose-a-long-password
```

1. Use at least 10 characters. Restart the site after setting or changing it.
2. Open <http://localhost:4200/admin> and enter the password.

Until `ADMIN_PASSWORD` is set, the admin panel stays locked. Changing the password signs out everyone who is signed in. Share it only with people who should manage the site.

### Sample listings

The first start adds six **sample** listings (stock photos, invented names and prices) so the site isn't empty. They are labelled "Sample" on the website and in the admin panel. Replace them with real properties: edit and save one (that removes the label), or delete them. `python manage.py unseed` deletes them all at once.

## Settings (.env)

Copy `.env.example` to `.env` and fill it in. `.env` is never served to visitors and is excluded from git.

| Key | What it is |
| --- | --- |
| `ADMIN_PASSWORD` | The password for the admin panel (10+ characters). |
| `OPENAI-KEY` | Your OpenAI API key. Turns the AI answers on. Without it, chat messages go straight to the team. |
| `OPENAI_MODEL` | Optional. Default `gpt-4.1-mini`. |
| `EMAIL` | The inbox that receives enquiries, inspection requests and chat leads. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` | The mailbox the site sends from. **No email is sent without these.** Enquiries are still saved in the admin panel. |
| `SMTP_FROM` | Optional sender address, if different from `SMTP_USER`. |
| `MAIL_DRY_RUN` | `true` prints emails in the terminal instead of sending them. For testing. |
| `SITE_URL` | The public address: `https://properties.bdventuresltd.com`. Used in emails, the sitemap and link previews. With `https://`, admin cookies become secure-only. **Set this on the server.** |
| `TRUST_PROXY` | `1` behind Nginx on the same server; `cloudflare` behind Cloudflare. Lets rate limits see the visitor's real IP. |
| `SECRET_KEY` | Signs admin sign-in cookies. Leave empty and one is generated in `data/secret.key`. |
| `SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD` | **Required.** The site's own database user (`bdv_app`) and its password. See "Database" above. |
| `SUPABASE_DB_HOST` | The Supabase connection server for this project. Already set. |
| `DATABASE_URL` | Optional. A full connection string instead of the two lines above. |
| `DB_SCHEMA` | Optional. The schema for the site's tables. Default `bdv`. |
| `DB_POOL_SIZE` | Optional. Most database connections at once. Default 8. |
| `NTFY_TOPIC` | Optional. ntfy topic for phone alerts about chats (see "The chat"). `NTFY_SERVER`, `NTFY_TOKEN` for your own ntfy server. |
| `DATA_DIR` | Where uploaded photos (and the old SQLite file) live. Default `./data`. |
| `ASSET_BASE_URL`, `MEDIA_BASE_URL` | Optional CDN addresses for `/assets` and `/media` (see below). |
| `PORT`, `HOST`, `RELOAD` | Server port (4200), address (`127.0.0.1`), and auto-restart while editing code. |

### Email with Gmail

1. Turn on 2-Step Verification on the Google account.
2. Create an **App Password** at <https://myaccount.google.com/apppasswords>.
3. Fill in `.env`:
   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=465
   SMTP_USER=properties.bdventures@gmail.com
   SMTP_PASS=<the 16-character app password>
   ```

For better delivery once you have your own domain, use a mailbox on it (Zoho, Google Workspace, Microsoft 365) and set up SPF and DKIM.

## Deploying to your own server

These steps are for Ubuntu 22.04/24.04 (any Linux VPS works the same way). This site lives at **`https://properties.bdventuresltd.com`**; the main domain and other subdomains are free for other websites.

**1. Point the subdomain at the server.** In the DNS settings where you bought `bdventuresltd.com`, add an **A record** with name/host `properties` and value = the server's IP address. (Or add one wildcard A record, name `*`, so every future subdomain such as `shop.bdventuresltd.com` reaches the server without coming back here.) DNS changes can take from a few minutes to a few hours to work.

**2. Install the software and copy the project.**

```
sudo apt update && sudo apt install -y python3 python3-venv nginx certbot python3-certbot-nginx ffmpeg
sudo adduser --system --group --home /srv/bd-ventures bdventures
# copy this project folder to /srv/bd-ventures (git clone, scp or rsync). Don't copy .venv or data/.
cd /srv/bd-ventures
sudo -u bdventures python3 -m venv .venv
sudo -u bdventures .venv/bin/pip install -r requirements.txt
sudo -u bdventures mkdir -p data
```

**3. Settings.** Create `/srv/bd-ventures/.env` from `.env.example`. On the server, set at least:

```
ADMIN_PASSWORD=...
OPENAI-KEY=...
EMAIL=properties.bdventures@gmail.com
SMTP_HOST=... SMTP_USER=... SMTP_PASS=...
SITE_URL=https://properties.bdventuresltd.com
TRUST_PROXY=1
HOST=127.0.0.1
```

Then lock the file: `sudo chown bdventures: .env && sudo chmod 600 .env`.

**4. Start the site as a service.**

```
sudo cp deploy/bd-ventures.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now bd-ventures
sudo journalctl -u bd-ventures -n 30        # the startup log: AI chat, email and admin status
```

**5. Nginx and HTTPS.** `deploy/nginx.conf` is already set for `properties.bdventuresltd.com`:

```
sudo cp deploy/nginx.conf /etc/nginx/sites-available/bd-ventures
sudo ln -s /etc/nginx/sites-available/bd-ventures /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d properties.bdventuresltd.com
```

Open `https://properties.bdventuresltd.com/admin` and sign in with `ADMIN_PASSWORD`.

**6. Lighter videos for phones.** `sudo -u bdventures sh deploy/make-mobile-videos.sh`. This creates 960-pixel versions of the homepage films, about a quarter of the size. Phones and slow connections then get these automatically.

**7. Backups.** `deploy/backup.sh` saves every table (as JSON) and the uploaded photos daily, and keeps 30 days. Supabase also backs up the database daily on its paid plans (Free plan projects have no automatic backups), so this script matters. To set it up, run `sudo chmod +x deploy/backup.sh && sudo crontab -u bdventures -e`, then add this line:

```
30 2 * * *  /srv/bd-ventures/deploy/backup.sh >> /srv/bd-ventures/data/backup.log 2>&1
```

Copy `/var/backups/bd-ventures` off the server as well, for example to another machine or to cloud storage. To restore a backup:
- **Photos:** copy the backup's `uploads/` into `data/`.
- **Database:** the JSON files hold every row of every table. To restore after a disaster, ask a developer to load them into a fresh schema (the same tables are created on start); for a full Postgres-level copy, use `pg_dump --schema=bdv "$DATABASE_URL"` too.

**Updating the site later:**
1. Copy the new files over the old ones, keeping `.env` and `data/`.
2. Run `.venv/bin/pip install -r requirements.txt`.
3. Run `sudo systemctl restart bd-ventures`.

**Adding another website later** (e.g. `shop.bdventuresltd.com`): run it on its own port (not 4200), copy `deploy/nginx.conf` to a new file in `/etc/nginx/sites-available/` with its own `server_name` and port, enable it, reload Nginx, and run `sudo certbot --nginx -d shop.bdventuresltd.com`. With the wildcard DNS record, no DNS change is needed. The websites don't share sign-ins or data.

**Notes**
- Run a single process: `python main.py` as in the service file (Postgres handles concurrent writes). Don't use several uvicorn or gunicorn workers. The spam rate limits live in memory, and one process easily handles a site of this size.
- Firewall: allow only SSH, 80 and 443 (`sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable`). Port 4200 stays private.

### CDN and faster loading

Built in:
- Every CSS, JS and image URL carries a version (`?v=…`), so browsers keep files for a year and fetch them again only when they change.
- Uploaded photos are stored in three sizes, and each device downloads the size it needs.
- Maps, 3D tours and videos load only when needed.

**Cloudflare (free plan, recommended).**
1. Add the domain to Cloudflare and switch your nameservers to theirs.
2. Turn the proxy (orange cloud) on for `@` and `www`.
3. Set SSL/TLS to **Full (strict)**.

Cloudflare then caches `/assets/` and `/media/` at its edge locations, including Lagos. Then:
- Set `TRUST_PROXY=cloudflare` in `.env`.
- Make the server accept web traffic only from Cloudflare. Their IP ranges are at <https://www.cloudflare.com/ips/>.

**Another CDN, or a separate static domain.** Set `ASSET_BASE_URL=https://cdn.example.com/assets` and `MEDIA_BASE_URL=https://cdn.example.com/media`, with the CDN pulling from your site.

## Search engines and link previews

Built in:
- `/sitemap.xml` lists every public property.
- `/robots.txt` points to the sitemap and keeps `/admin` and `/api` out of search.
- Every property page tells Google its price, location and photos (structured data).
- Pages carry link-preview tags for WhatsApp, Facebook, X and LinkedIn.

After launch:
1. **Google Search Console** (<https://search.google.com/search-console>):
   1. Add the domain and verify it with the DNS record Google gives you.
   2. Submit `https://properties.bdventuresltd.com/sitemap.xml`.
2. **Google Business Profile** (<https://business.google.com>):
   1. Create the profile as "BD Ventures", category **Real estate agency** (add **Real estate developer**).
   2. Use exactly the same address and phone as the website: H 153, Road 3, Ikota Shopping Complex, VGC, Lekki, Lagos · +234 808 313 2836.
   3. Add the website link, opening hours and photos of the office and completed projects.
   4. Verify by postcard, phone or video, as Google offers.
   5. Ask happy clients for Google reviews.
   6. Once verified, send me the profile's Maps link and I'll point the website's map link at your exact pin.
3. **Bing Webmaster Tools**: import the site from Search Console in one click.

## The chat

**Visitors don't sign in.** Their browser keeps a random conversation code, and every message is stored in the database. The code is remembered for **90 days from the visitor's last message**: each message restarts the 90 days. Closing the tab, reloading or coming back days later shows the same conversation. "New chat" starts over.

**When the chat opens, the visitor chooses:**
- **BD Assistant (AI)** answers straight away, day or night. The visitor can press **Chat with a human** at any time, or simply ask for a person, and the AI hands the chat over.
- **A human**: they give their name (required) and a phone or email (optional), then write. Their messages go to you, and BD Assistant stays quiet. They can switch to the AI with **Ask BD Assistant**.

**How you reply:**
1. You get an email when a visitor writes to a human (at most one per conversation every 15 minutes), and the admin sidebar shows how many chats are waiting.
2. **Chats** is an inbox: one row per visitor, with their name, phone or email, the last message and whether they're **online now**. It refreshes itself. Search by name, phone or message; filter by **Waiting for you**, **Human chats**, **AI chats** or **Became leads**.
3. Open a conversation to read all of it (AI answers included) and reply. The visitor sees your reply within a few seconds if their chat is open; otherwise their chat button shows a badge, or they see it when they come back. If they gave an email, you can also email your reply.
4. Replying to an AI chat takes it over: BD Assistant goes quiet. **Hand back to BD Assistant** turns it on again.

**Phone notifications (ntfy):** install the free **ntfy** app (Android or iPhone), tap **+** and subscribe to the topic in `NTFY_TOPIC`. You'll get an **urgent** alert when a visitor asks for a human (or BD Assistant hands one over), an urgent alert for each new message until you reply (then high priority), at most one a minute per chat, and a **quiet** notification when someone starts an AI chat. Tap it to open the conversation (set `SITE_URL` so the link works on your phone). In the app, allow the topic to override Do Not Disturb so urgent alerts always sound. `python manage.py notify-test` sends a test. Every other visitor action alerts you too: **inspection bookings** (urgent), **enquiries** and **leads BD Assistant collects** (high), property-alert sign-ups, confirmations and cancellations, and a visitor switching back to the AI (quiet). Topics on ntfy.sh are readable by anyone who knows the name, so use a long, hard-to-guess one; alerts include the visitor's name and what they asked, and phone numbers and email addresses are removed, even ones typed into a message.

Every conversation is saved until you delete it. When a visitor leaves a phone or email, a lead is created too, so they also appear under **Leads**.
If `OPENAI-KEY` is missing, every chat message goes straight to the team.

## The AI assistant

- **Scope**: BD Ventures and real estate only. It answers questions about buying, selling, renting, investing, title documents and mortgages. Anything else gets a polite one-line refusal.
- **BD's own listings**: it knows every published listing (summary in its instructions, refreshed with each message) and can search them all with full details: description, features, title document, payment plan and price. When a visitor describes what they want, it recommends the BD properties that fit and explains why. Keep listings complete in the admin panel: it can only advise from what's written there.
- **Prices**: it never guesses. It looks up the Nigeria Property Centre House Price Index and current listings, and always links the source (data licensed CC BY 4.0; cached for 6 hours). It also knows BD's own published listings and links to them.
- **Leads**: when a visitor asks to be contacted and gives a name and phone or email, the assistant saves a lead. The team gets an email with the transcript, and the lead appears under **Leads**.
- **Transcripts**: every conversation appears under **Chats**. Use them to see what people ask about.
- **Company facts**: these come from `data/company.md`. Edit that file and the change applies from the next message.
- **Limits**: 30 messages per visitor every 10 minutes, and only the last 14 messages are sent to OpenAI.

## Inspections

Visitors pick a day and time on a property page. Available times come from **Settings → Inspection times**:
- The default is weekdays 10:00–16:00 and Saturday mornings, with at least 18 hours' notice, up to 21 days ahead.
- You can also block out closed dates there.

When a visitor books:
- The team gets an email.
- The visitor gets an acknowledgement with a calendar invite.

Confirm or cancel bookings under **Inspections**; the visitor is emailed either way. A time that's already taken can't be booked twice.

## Before launch

- Replace the **sample listings** with real ones.
- Add **completed projects** and **testimonials**, from real clients with their permission.
- Fill in real figures in `templates/index.html`: the stats in `#about` (years, homes delivered, developments, on-time %), and confirm the FAQ answers (marked `DRAFT`).
- Have a lawyer review the **privacy notice** (`templates/privacy.html`) against the Nigeria Data Protection Act 2023.
- Add the **social links** in the footer (`templates/base.html`; they point to `#`).
- Fill in the `TODO` lines in `data/company.md`.

## Maintenance commands

```
python manage.py check                  test the database connection and count rows
python manage.py backup [FOLDER]        back up every table (JSON) and the photos
python manage.py import-sqlite [FILE]   copy an old SQLite database into an empty Postgres database
python manage.py seed | unseed          add / delete the sample listings
```

## Logo

The logo is the polished-gold arch. The master file is `public/Polished Gold BD Ventures Logo.png`; the web versions in `public/assets/brand/` are cut from it:

| File | Used for |
| --- | --- |
| `bd-mark.webp` | The arch and BD on their own: hero, menu bar, menu, chat header |
| `bd-wordmark.webp` | The gold "BD VENTURES" lettering beside the mark |
| `bd-ventures-logo.webp` | The full logo, in the footer and on the admin sign-in page |
| `favicon-32.png`, `favicon-48.png` | Browser tab |
| `apple-touch-icon.png`, `icon-192.png`, `icon-512.png` | Phone home-screen and app icons (`public/site.webmanifest`) |

## Credits

- Hero films and still: from the MotionSites "Stratum" design (see `idea.md`).
- Sample property photos: Unsplash (free licence).
- Market data: Nigeria Property Centre (CC BY 4.0), fetched live.
- Exchange rates: open.er-api.com, or your own rates under Settings.
- Fonts: Inter and Chakra Petch (SIL Open Font License).
