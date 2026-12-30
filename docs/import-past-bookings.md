# Importing the past bookings spreadsheet

A one-off import, run by `scripts/import_past_bookings.py`. It previews by default and saves only with `--commit`.
It is safe to run again: a row matching an existing appointment (same client email or name, shoot date within
3 days) only fills in missing contact details.

The spreadsheet and database dumps hold client details, and dumps also hold the Jotform API key. Keep them
**outside the repository** and delete them when you are done.

## Before you run it

- Each Package name of the sheet (`Name` column) is the Jotform alias of exactly one Package, which has a price,
  or is linked to one in the names file.
- Each Add-on name of the sheet (`Add-ons` column) is the Alias of an Add-on, which has a price, or is linked to one
  in the names file.
- Each photographer of the sheet is a member of the business. The business owner has the `owner` role: they earn
  no Commission.
- The photographer is not reliable on Gabby Sy's and Jessica Malmenaide's rows: pass them as `--unassigned`. Their
  bookings are saved as `needs_assignment`, with no member and no Commission, until an Appointment Correction picks
  the photographer.
- The sheet has a tab named `Submissions`, or the bookings are its first tab (else pass `--sheet-name`).

## The names file

Sheet names that differ from the catalogue's Aliases are linked by id, in a JSON file passed with `--names`:

```json
{"packages": {"DISNEYLAND - 1 HR": 7}, "addons": {"Privacy Opt Out Casual": 7}}
```

Where one sheet name stands for two Packages (a Personal Branding row written like a Tourist one), link that row
alone by its sheet ID: `"row_packages": {"341": 13}`.

The ids belong to one database: check them (`SELECT id, name FROM package;`, `SELECT id, name FROM addon;`) on the
one you are about to use. Spacing and capitals in the names do not matter.

Find the business and member ids (`psql`, on the database you are about to use):

```sql
SELECT id, name FROM businesses;
SELECT m.id, u.name, m.role FROM business_members m JOIN "user" u ON u.id = m.user_id WHERE m.business_id = 7;
```

## The hosted database has no migration history

It has no `alembic_version` table (checked on the dump of 2026-12-28), so `alembic upgrade head` would try to create
tables that exist. Record once where its schema stands, **only if that table is missing** (`\dt` in `psql`), before
the first upgrade:

```sh
alembic stamp a1c0de000006
```

That revision is right while `appointments.package_id` is still `NOT NULL`.

## 1. Rehearse on a copy of the hosted database

On the Pi, in the project folder:

```sh
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/photo-app.dump
```

On your computer (PowerShell, from the project folder; `createdb` and `pg_restore` are in PostgreSQL's `bin`):

```powershell
scp <pi>:photo-app.dump $HOME\photo-app.dump
createdb -h localhost -U postgres photo_app_rehearsal
pg_restore -h localhost -U postgres --no-owner -d photo_app_rehearsal $HOME\photo-app.dump

$env:DB_NAME = "photo_app_rehearsal"   # wins over .env for this terminal
alembic stamp a1c0de000006   # see above
alembic upgrade head
python scripts/import_past_bookings.py --sheet $HOME\bookings.xlsx --business-id 7 `
    --photographer "Pinhas Cohen=9" --photographer "Carolina Evanno=10" `
    --unassigned "Gabby Sy" --unassigned "Jessica Malmenaide" --names $HOME\names.json
```

Read the rejected rows and fix the sheet or the app setup. Run again with `--commit`, check the appointments and
the business overview, then run once more: it must report `created: 0`. Close the terminal (or
`Remove-Item Env:DB_NAME`) so later commands use your usual database.

## 2. Run it on the Pi

The database is not reachable from outside, so the script runs in a container next to it. The image only holds
`app/`: the script, the migrations and the sheet are mounted.

```sh
# on your computer
scp bookings.xlsx names.json <pi>:import/

# on the Pi, in the project folder
git pull
docker compose build api
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/before-import.dump
docker compose run --rm -v "$PWD/alembic:/srv/alembic:ro" -v "$PWD/alembic.ini:/srv/alembic.ini:ro" \
    api alembic stamp a1c0de000006   # see above
docker compose run --rm -v "$PWD/alembic:/srv/alembic:ro" -v "$PWD/alembic.ini:/srv/alembic.ini:ro" \
    api alembic upgrade head
docker compose up -d api

docker compose run --rm -v "$PWD/scripts:/srv/scripts:ro" -v "$HOME/import:/import:ro" \
    api python scripts/import_past_bookings.py --sheet /import/bookings.xlsx --business-id 7 \
    --photographer "Pinhas Cohen=9" --photographer "Carolina Evanno=10" \
    --unassigned "Gabby Sy" --unassigned "Jessica Malmenaide" --names /import/names.json
```

Compare the preview with the rehearsal, then repeat the last command with `--commit`. Delete `~/import` and the
dumps afterwards. The ids above are examples: use the ones the queries returned.
