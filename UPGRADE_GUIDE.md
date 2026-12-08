# KnowledgeHub — Upgrade to v2 (User Panel + Admin additions)

This upgrade adds the full Student/Member Panel, plus Authors, Publishers,
Borrow Requests, Reservations, Activity Logs, Reports, Settings, and Backup &
Restore to the Admin Panel, plus Search, Book Details, Register and Contact to
the public site.

## Step 1 — Run the database migration (do this FIRST)

1. Open phpMyAdmin → click the **knowledgehub** database → click the **SQL** tab
2. Open `migration_v2.sql` (in this folder) in Notepad, copy everything
3. Paste it into the SQL box in phpMyAdmin and click **Go**

If you get an error saying a column/table already exists, that's fine — it just
means that part was already applied; the rest will still go through if you
paste it again (skip that single line, or ignore it).

## Step 2 — Copy these files into your existing KnowledgeHub folder

**Changed file (replace it):**
- `app.py`

**Changed files (replace them) inside `templates/`:**
- `base.html`
- `index.html`
- `login.html`

**Changed file (replace it) inside `static/css/`:**
- `style.css`

**New files — just copy the whole `templates/` and `static/` folders from this
package into your project and choose "Replace" when prompted; anything with a
new name will simply be added alongside your existing files.**

New template files added:
```
search.html, book_details.html, register.html, contact.html,
member_login.html, member_dashboard.html, member_wishlist.html,
member_history.html, member_notifications.html, member_membership.html,
member_profile.html, member_requests.html,
authors.html, publishers.html, borrow_requests_admin.html,
reservations_admin.html, book_requests_admin.html, activity_logs.html,
reports.html, settings.html, backup.html
```

**New root file:**
- `migration_v2.sql`

## Step 3 — Restart Flask

Stop the server (Ctrl+C in the terminal running `python app.py`) and start it
again:
```
python app.py
```

## Step 4 — Try it out

- Public catalog: http://127.0.0.1:5000/search
- Register a student account: http://127.0.0.1:5000/register
- Student/Member login: http://127.0.0.1:5000/member/login
- Admin login (unchanged): http://127.0.0.1:5000/login

As admin, you'll now see extra sidebar links: Authors, Publishers, Book
Requests, Borrow Requests, Reservations, Activity Logs, Reports, Backup &
Restore, Settings.

## Notes

- A member must **Register** (or be given a password by an admin directly in
  the database) before they can log in — members added the old way through
  Admin → Members won't have a password set, so they can't log in until they
  register with the same Student ID/email, or you set one for them manually.
- Reports export as CSV (opens fine in Excel/Google Sheets) rather than a
  formatted PDF, to keep the setup dependency-free.
- Backup/Restore works by dumping/restoring plain SQL `INSERT` statements for
  the main tables — no external `mysqldump` tool required.
