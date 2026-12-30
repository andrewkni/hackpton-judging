# Installation and owner access

[Event-day guide](../README.md) · [Architecture](architecture.md) · [Render staging](#render-staging)

## Local development

Use Docker Compose, Python 3.13 and Node.js 24. Start in the repository root. Docker runs PostgreSQL 17 on port 5432. FastAPI and Next.js run in separate terminals.

### 1. Prepare the API

```sh
docker compose up -d --wait db
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp -n .env.example .env
```

For a new installation, generate a key once in the activated environment.

```sh
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

In `backend/.env`, uncomment `JUDGE_CODE_ENCRYPTION_KEY` and paste the value after the equals sign. Keep the same key across restarts so the organizer can read previously issued codes. Keep secrets out of Git.

Check that `DATABASE_URL` points to the intended local database. An exported shell variable takes precedence over the file.

### 2. Organizer access

From the activated backend environment, apply migrations and create the installation owner.

```sh
alembic upgrade head
python create_owner.py
```

Enter an email, a username (3–32 characters) and a password (15–128 characters). Sign in with the username or email and password. The app has one owner and no public registration.

**Reset a password or clear a lockout** by running `python create_owner.py` against the same database with the existing email, the same username and a new password. This ends existing owner sessions. Entering a different username renames the account.

Start the API in this terminal.

```sh
fastapi dev main.py
```

### 3. Start the frontend

In a second terminal, from the repository root, run

```sh
cd frontend
npm ci
npm run dev
```

Open [the home page](http://127.0.0.1:3000), choose **Organizer sign-in** and create a test event. Try the [sample Devpost CSV](examples/devpost.csv).

**“Open the app from its configured address”** means the browser origin differs from the API’s `APP_ORIGIN`. The default is `http://127.0.0.1:3000`. Match the scheme, host and port exactly. Restart FastAPI after changing the value. For phones, use a shared HTTPS address. Loopback on a phone points to the phone itself.

## Render staging

The [Blueprint](../render.yaml) defines two web services and PostgreSQL using free plans in Oregon. Use staging for development with sample data. Free services can sleep and the database is temporary.

1. Create a Blueprint instance from the repository and branch you want to preview. Supply a separate `JUDGE_CODE_ENCRYPTION_KEY` using the generator above.
2. The API gets the internal database URL and runs migrations at startup. The Blueprint sets `API_ORIGIN` on the frontend and `APP_ORIGIN` on the API.
3. Once migrations finish, copy the staging database’s **External Database URL**. From a local activated backend environment in zsh or bash, run the following and paste the URL at the hidden prompt.

```sh
printf 'Staging database URL: '
read -rs staging_url
printf '\n'
DATABASE_URL="${staging_url:?Missing staging URL}" python create_owner.py
unset staging_url
```

4. Open the frontend’s HTTPS URL and sign in with the staging owner. Use that same URL on your phone.

### Verify staging performance settings

Record the deployed commit and both checks below before comparing staging
with the [local measurements](performance.md).

**Native selector.** Sync the updated Blueprint and deploy the API. Check that
the build log shows CMake building `_native`. Look for
`Batch selector loaded: optimizer._native` in both the build log and the
running API's startup logs for that deploy. Confirm that the API started
successfully. The Blueprint sets `REQUIRE_NATIVE_SELECTOR=1`, so an unavailable
extension fails the import. If the startup line is missing, check the deployed
revision, build command and flag before benchmarking.

**HTTP compression.** Use the staging frontend in a signed-in browser with a
populated rehearsal event. The frontend proxies API requests, so this measures
what organizers actually receive.

1. Open the browser's Network panel, disable caching, open the live dashboard
   and select the batch log tab. Wait for a fresh poll.
2. Inspect the GET requests ending in `/live/dashboard` and `/live/batch-log`.
   Confirm HTTP 200, JSON content and an `Accept-Encoding` request header
   offering compression. Skip redirects, errors and cached responses.
3. Record each response's `Content-Encoding` and encoded and decoded body
   sizes. An encoding such as `gzip`, `br` or `zstd` confirms compression.
   Missing or `identity` encoding means that response arrived uncompressed.
   If the log is tiny, repeat with a late event.

For exact body byte counts, run this in the frontend browser console after
the polls. It reads existing request timings without printing event data.

```js
console.table(performance.getEntriesByType("resource")
  .filter(r => /\/live\/(dashboard|batch-log)$/.test(new URL(r.name).pathname))
  .slice(-6)
  .map(r => ({
    endpoint: new URL(r.name).pathname.split("/").pop(),
    encoded: r.encodedBodySize,
    decoded: r.decodedBodySize,
  })))
```

Use nonzero sizes to calculate savings as `1 - encoded / decoded`. If both
large responses already arrive compressed, keep the current configuration.
Otherwise measure CPU and bytes before and after enabling compression at one
layer, then repeat this browser check.

## Batch selector

The Python selector works without a compiler. To build the optional C++20 extension from the repository root, run

```sh
cd backend
source .venv/bin/activate
python -m pip install -r optimizer/requirements.txt
cmake -S optimizer -B optimizer/build -DCMAKE_BUILD_TYPE=Release
cmake --build optimizer/build
python -c "import optimizer._native"
```

Rebuild after C++ changes and restart FastAPI. Keep the [C++ search](../backend/optimizer/selector.cpp) and [Python fallback](../backend/optimizer/reference.py) in sync. If candidate fields change, update the [bindings](../backend/optimizer/bindings.cpp) too.

## Checks

With the backend virtual environment active, run `python -m ruff check .` from the repository root to lint the backend, tests, migrations and performance scripts. For an existing environment, install Ruff with `python -m pip install -r backend/requirements-dev.txt` first.

Use a separate disposable PostgreSQL database for backend tests. From the activated backend directory with `DATABASE_URL` pointing to that database, run

```sh
alembic upgrade head
RUN_EVENT_REHEARSAL=1 python -m pytest -q
```

From the frontend directory, run

```sh
node --test tests/*.test.mjs
npm run format:check
npm run lint
npm run typecheck
npm run build
```

Run `npm run format` in the frontend directory to apply Prettier. CI checks formatting with `npm run format:check`.

CI runs `npm run lint` with zero warnings allowed. Existing React Hooks and image findings are counted by file and rule in [eslint-suppressions.json](../frontend/eslint-suppressions.json). After fixing a baseline finding, run `npm run lint -- --prune-suppressions` and commit the reduced counts.

The [CI workflow](../.github/workflows/ci.yml) also builds the native selector before running the backend suite.

### Organizer browser tests

Use the local Compose PostgreSQL service and the backend virtual environment from setup. Stop any running Next.js dev server for this checkout first. From the repository root:

```sh
docker compose up -d --wait db
source backend/.venv/bin/activate
cd frontend
npm ci
npx playwright install --with-deps chromium webkit
npm run test:e2e
```

Playwright starts Next.js on 127.0.0.1:3100 and FastAPI on 127.0.0.1:8100. Leave both ports free. The API runner uses the Compose credentials on 127.0.0.1:5432, creates a unique `judging_e2e_<uuid>` database, applies migrations, and seeds a temporary organizer. It ignores the application database URL and drops its own database at shutdown. CI builds Next.js with `API_ORIGIN=http://127.0.0.1:8100` and runs the production server.

Desktop Chromium and iPhone-sized WebKit cover login, logout, event creation, switching and autosave. Run `npm run test:e2e -- setup.spec.ts` for venue mapping, judge check-in, personal codes, Devpost imports and table assignments. Each test server generates its own temporary judge code encryption key.

Run `npm run test:e2e -- sync.spec.ts` for the two-session Chromium checks. These cover settings, venue maps, judge drafts during check-in, conflicting team assignments and practice status on the readiness panel. Each browser signs in independently and allows up to 15 seconds for an update to appear.

Use `npm run test:e2e:headed` to watch the browsers or `npm run test:e2e:ui` to debug individual steps.

Run `npm run test:e2e -- judge.spec.ts` for the judge workflows on both browsers. Separate organizer and judge sessions exercise check-in, practice completion, the automatic switch to live judging, saved visits and notes, ranking, submission and the organizer batch log.

Run `npm run test:e2e -- scoring.spec.ts` on both browsers to check finalist standings. The test submits two ballots through the organizer API and checks review counts, absences, averages and ties across two tracks. It then corrects a ballot through the dashboard after judging closes and verifies the history and updated standings after a reload.

Run `npm run test:e2e -- mobile.spec.ts` to check event ID alignment and finalist cards at 320, 393 and 430 CSS pixels in Chromium and WebKit. Chromium also compares the event card, judge header and finalist card at 393 pixels against the images in `e2e/screenshots`. The tests mask generated codes in screenshots and check their placement separately.

For intentional design changes, review the screenshot differences first. Run `npm run test:e2e -- mobile.spec.ts --project=chromium --update-snapshots=all`, inspect the new images and commit them with the change.

Open the latest report with `npm run test:e2e:report`. Failed tests include screenshots and traces. On CI, download the `playwright-report` artifact within seven days, extract it and run `npx playwright show-report <extracted-directory>` from the frontend.
