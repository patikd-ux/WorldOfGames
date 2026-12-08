# World of Games (WoG)

Three games you can play in the console or in the browser, with a shared score and a
player leaderboard stored in MySQL, and a Flask web service that shows them. Built as a
cumulative DevOps course project.

## Games
1. **Memory Game** - a sequence of numbers appears for 0.7 seconds; repeat it in the same order.
2. **Guess Game** - guess the secret number the computer chose, between 1 and the difficulty.
3. **Currency Roulette** - estimate the ILS value of a random USD amount, using a live exchange rate.

Difficulty ranges from 1 (easiest) to 5 (hardest). Each win adds `(difficulty * 3) + 5`
points (8, 11, 14, 17 or 20) to one shared total. A loss or a cancelled round adds nothing.
The console and the browser use the same game rules and the same score.

## Leaderboard
The same points are also credited to the player who won, by the name entered at the start
of the game. The score page shows a table under the total:

| Column | Meaning |
|---|---|
| Rank | Sorted by score, highest first (ties alphabetically); the top three get 🥇🥈🥉 |
| Player | The name entered at the start: spaces trimmed, up to 50 characters, `Guest` if empty. Upper and lower case count as the same player |
| Score | All points this player has won |
| Wins | Number of rounds this player has won |

The most recent winner is highlighted with a "last win" tag.

## Play in the browser
The web games (`MainWeb.py`) follow this flow:

| Page | Route | What happens |
|---|---|---|
| Introduction | `/` | Enter your name |
| Game selection | `/gamepicker` | Choose a game and a difficulty; the server starts a round |
| Guess Game | `/guessgame/<round_id>` | Enter a number from 1 to the difficulty |
| Memory Game | `/memorygame/<round_id>` | The sequence shows for 0.7 seconds, then the answer form |
| Currency Roulette | `/currencygame/<round_id>` | Guess the ILS value of the USD amount shown |
| Result | `/result/<round_id>` | Won or lost, the correct answer, and links to a new round and the score |

Three rules are enforced on the server:

- **The answer never reaches the browser.** The secret number, the memory sequence and the
  correct ILS value are stored in MySQL (`game_rounds`). The browser only gets a random
  32-character round id.
- **A round counts once.** The server decides the result and the points. Finishing a round
  locks its row, marks it won or lost and adds the points in one transaction. Refreshing the
  result page or sending the same answer again shows the saved result and adds nothing.
- **Input is checked on the server**, with the same functions as the console game, even though
  the browser forms also check it.

In the Memory Game the sequence is removed from the page after 0.7 seconds, not only hidden,
and it is sent only on the first view of a round: a refresh shows the answer form without it.
If the exchange-rate service is not available, Currency Roulette shows a clear error, starts
no round and changes no points.

## Components
| File | Responsibility |
|---|---|
| `MainGame.py` | Console entry point: asks for the player name and starts the menu |
| `Live.py` | Welcome message, main menu, game selection; awards points after a win |
| `GuessGame.py`, `MemoryGame.py`, `CurrencyRouletteGame.py` | Game rules, shared by the console and the browser; input checks (`parse_numbers`, `parse_guess`) without `input()` or `print()` |
| `MainWeb.py` | Flask web games: introduction, game selection, a page per game, result |
| `Rounds.py` | Web rounds in MySQL: start a round, show the memory sequence once, finish a round exactly once |
| `Score.py` | The points formula; saves a win (total + leaderboard) in one MySQL transaction; reads the score and the ranking |
| `Database.py` | Builds the MySQL connection address from environment variables |
| `Utils.py` | `BAD_RETURN_CODE`, `Screen_cleaner` and the shared number check (`parse_number_in_range`) |
| `MainScores.py` | Flask web service that shows the score and the leaderboard (`templates/score.html`) |
| `templates/` | `base.html` (shared layout) and one page per step of the web flow, plus `score.html` |
| `alembic.ini`, `migrations/` | Database migrations (Alembic): the tables are created and changed only here |
| `Dockerfile` | One image for the score service and the migrations (runs as a regular user, not root) |
| `docker-compose.yml` | The stack: `mysql`, `migrate`, `scores` |
| `docker-compose.test.yml` | Isolated test stack: in-memory MySQL with known test data |
| `.env.example` | Template for the database settings (copy it to `.env`) |
| `tests/test_score.py`, `tests/test_web.py` | Unit tests (pytest): score rules and the web flow |
| `tests/conftest.py` | Shared test setup (a database that cannot be reached) |
| `tests/seed-test-data.sql` | Known data for the test stack |
| `tests/e2e.py` | Selenium browser test of the score service |

## Requirements
- Python 3.10+
- Git
- Docker Desktop (MySQL always runs in a container, also when you play from the console)
- Internet connection (for Currency Roulette and for the first image download)
- Google Chrome (for the browser test; Selenium finds the matching driver itself)

Python dependencies are pinned in `requirements.txt` (`requests`, `Flask`, `PyMySQL`,
`SQLAlchemy`, `alembic`, `selenium`, `pytest` and their dependencies).

## Where the data is stored
Everything lives **only** in MySQL, in the `games` database:

| Table | Columns | Content |
|---|---|---|
| `users_scores` | `user_id`, `score` | One row: `user_id = 1` holds the shared total of all games |
| `player_scores` | `player_name`, `score`, `wins`, `last_win_at` | One row per player (the leaderboard) |
| `game_rounds` | `round_id`, `game`, `difficulty`, `player_name`, `secret`, `answer`, `status`, `points`, `created_at`, `shown_at`, `finished_at` | One row per browser round: its secret answer and, once finished, its result |

- A win is saved with **atomic increments** (`INSERT ... ON DUPLICATE KEY UPDATE score = score + N`)
  inside **one transaction**: the total and the player's row are saved together or not at all,
  and two wins at the same moment never overwrite each other.
- A browser round goes from `open` to `won` or `lost` only once; its points are added in the
  same transaction.
- No row yet means no wins yet (score `0`). A database that cannot be reached is reported as an
  error: the console says the points were not recorded, the score page answers with HTTP 500
  and the web games with HTTP 503. There is no fallback to a file or to memory.
- The data sits in the Docker volume `worldofgames_wog-mysql-data`, so it survives rebuilds and
  new containers.

> Part 2 kept the score in `Scores.txt` and `PlayerScores.json`. Part 3 moved it to MySQL,
> so those files and the `SCORES_FILE_NAME` setting are no longer used.

## Configuration
All settings come from environment variables. Passwords are never written in code,
in the image or in Git.

| Variable | Used by | Value |
|---|---|---|
| `MYSQL_ROOT_PASSWORD` | MySQL | Administrator password (from `.env`) |
| `MYSQL_DATABASE` | MySQL, the app | Database name: `games` |
| `MYSQL_USER`, `MYSQL_PASSWORD` | MySQL, the app | The app's database user (from `.env`) |
| `WOG_DB_HOST` | the app | `mysql` inside Docker (the service name); default `localhost` on your machine |
| `WOG_DB_PORT` | the app | `3306` |
| `WOG_SCORE_URL` | web games | Where the "See the score" link points; default `http://localhost:8777/` |
| `WOG_EXCHANGE_API_URL` | web games | Optional, for tests only: another exchange-rate address, for example to simulate a failure |

`docker compose` reads `.env` by itself. Programs on your own machine (the console game,
the web games, `alembic`) need it loaded into the terminal first - see step 5 below.

## Startup order
`docker compose up` starts the services in this order, each one only after the previous one is ready:

```
mysql    health check passes ("healthy"); creates the empty "games" database on its first start
  -> migrate   runs "alembic upgrade head" once and exits with code 0
       -> scores   the web service, on http://localhost:8777
```

If MySQL is slow to start, `migrate` and `scores` simply wait. If MySQL stops later, the
service reports the error and recovers by itself once MySQL is back.

## How to run
Everything below runs on your own computer. Nothing connects to the author's machine, and
every copy of the project has its own database.

### 1. Get the project
```bash
git clone https://github.com/patikd-ux/WorldOfGames.git
cd WorldOfGames
```

### 2. Create and activate a virtual environment
```bash
py -m venv venv                  # Windows
# python3 -m venv venv           # Linux / macOS

source venv/Scripts/activate     # Windows (Git Bash)
# venv\Scripts\Activate.ps1      # Windows (PowerShell)
# source venv/bin/activate       # Linux / macOS
```
The prompt now starts with `(venv)`. Activate the venv again in every new terminal.

### 3. Install the dependencies and create your settings file
```bash
pip install -r requirements.txt
cp .env.example .env
```
Open `.env` and replace both `change-me` passwords with your own (letters and digits).
Do this **before** the first start: MySQL keeps the passwords it saw on its first start.

### 4. Start the stack
Start Docker Desktop and wait until the engine is running. Then:
```bash
docker compose up -d --build
docker compose ps -a
```
The first start takes about 30 seconds. `wog-mysql` should be `healthy`,
`wog-migrate` `Exited (0)` and `wog-scores` `Up`. Open http://localhost:8777: the score is `0`.

### 5. Play in the console
Load the settings into the terminal, then start the game:
```bash
set -a; source .env; set +a      # Git Bash / Linux / macOS
python MainGame.py
```
PowerShell instead of the first line:
```powershell
Get-Content .env | Where-Object { $_ -match '^[A-Z_]+=' } | ForEach-Object { $name, $value = $_ -split '=', 2; Set-Item "env:$name" $value }
```
Enter your name, choose a game and a difficulty from 1 to 5. Every win is saved in MySQL;
refresh http://localhost:8777 to see the new total and leaderboard.

### 6. Play in the browser
With the stack running (step 4) and the settings loaded (step 5):
```bash
python MainWeb.py
```
Open http://localhost:5001, enter your name and play. Wins appear on http://localhost:8777.
Stop the web games with `Ctrl+C`. (The web games run on your machine for now; their own
Docker image is the next project stage.)

### 7. Stop
```bash
docker compose down              # stops and removes the containers; the scores are kept
```
**Never use `docker compose down -v`** on real data: `-v` deletes the volume and every score in it.

### Run the score page without Docker (optional)
With MySQL running (step 4) and the settings loaded (step 5):
```bash
python MainScores.py
```
Open http://localhost:5000. Stop it with `Ctrl+C`.

### Troubleshooting
| Problem | Cause | Fix |
|---|---|---|
| `Missing setting MYSQL_USER` | The settings are not loaded in this terminal | Run the `set -a; source .env; set +a` line (step 5) |
| `required variable MYSQL_... is missing a value` from `docker compose` | There is no `.env` file | `cp .env.example .env` and set the passwords (step 3) |
| `Can't connect to MySQL server on 'localhost'` | The stack is not running | `docker compose up -d` (step 4) |
| `Access denied for user` | `.env` was changed after MySQL's first start | Put the original passwords back in `.env` |
| `wog-migrate` shows `Exited (1)` | A migration failed | `docker logs wog-migrate` shows the reason |
| The score page shows "Error: the score is not available" (HTTP 500) | The service cannot reach MySQL | `docker compose ps -a`, then `docker logs wog-mysql` |
| A web game shows "the game database is not available" (HTTP 503) | The web games cannot reach MySQL, or the settings are not loaded | Check the stack (step 4) and load the settings (step 5); the terminal running `MainWeb.py` prints the reason |
| `Table 'games.game_rounds' doesn't exist` | The database is at an older migration | `alembic upgrade head` (stack running, settings loaded) |
| Currency Roulette says it could not retrieve the exchange rate | No internet connection, or the rate service is down | Connect and try again, or play another game; no round was started |
| `port is already allocated` | Another program uses port 8777 or 3306 (for example a local MySQL) | Stop that program, or remove old containers with `docker compose down` |
| `Address already in use` from `MainWeb.py` | The web games are already running in another terminal | Use that one, or stop it with `Ctrl+C` |
| `error during connect` from `docker` | Docker Desktop is not running | Start Docker Desktop and run the command again |
| `ModuleNotFoundError` | The venv is not active in this terminal | Activate it (step 2) |

## Database migrations
The tables are created and changed only by Alembic migrations in `migrations/versions/`:

| Revision | Change |
|---|---|
| `4c6f5a005d7d` | Creates `users_scores` |
| `4ca6691a5549` | Creates `player_scores` |
| `1a0ec15cfaf1` | Creates `game_rounds` (browser rounds) |

- The `migrate` service runs `alembic upgrade head` on every `docker compose up`. Running it
  again is safe: Alembic records the applied revision in the `alembic_version` table and only
  runs new ones.
- Migrations hold the schema only. Test data lives separately in `tests/seed-test-data.sql`.
- Run them by hand from your machine (stack running, settings loaded):
  ```bash
  alembic current                # the revision the database is at
  alembic upgrade head           # apply new migrations
  ```
- Add a change: `alembic revision -m "describe the change"`, write `upgrade()` and
  `downgrade()` in the new file, then `alembic upgrade head`.

## Unit tests
```bash
python -m pytest -v            # from the project folder, with the venv active
```
The 45 unit tests need no Docker, no database and no internet connection:

- **Score rules** (`tests/test_score.py`): the points per difficulty (8 to 20), the player name
  rules, a database that cannot be reached (an error, never a silent `0`), a missing setting,
  and the score page (the score, and HTTP 500 on a database error).
- **Web flow** (`tests/test_web.py`): game selection and its validation, each game's win, loss
  and invalid input, a win counted once despite a repeated answer and refreshes, the memory
  sequence sent once and not cached, the correct currency value never in the page, the original
  currency margins, an exchange-rate failure (HTTP 503, no round), unknown rounds (404) and a
  database that cannot be reached (HTTP 503).

The web tests replace the database with an in-memory stand-in and fix the random values, in
the tests only. Use `python -m pytest` (not plain `pytest`) so that `import Score` works from `tests/`.

## Browser test (isolated test stack)
The browser test runs against a separate test stack that never touches your real scores:

| | Real stack | Test stack |
|---|---|---|
| Project name | `worldofgames` | `wog-test` |
| MySQL data | volume, kept | in memory (`tmpfs`): empty at every start, gone after `down` |
| Data | your wins | `tests/seed-test-data.sql`: total `100`, players Tester, Bob, Ana |
| Order | mysql -> migrate -> scores | mysql -> migrate -> **seed** -> scores |

Both use port 8777, so stop the real stack first (its scores stay in the volume):
```bash
docker compose down
TEST="docker compose -p wog-test -f docker-compose.yml -f docker-compose.test.yml"
$TEST up -d --build
python tests/e2e.py            # exit code 0 = pass, non-zero = fail
$TEST down
docker compose up -d           # back to the real stack
```
The test opens Chrome (headless) at `http://localhost:8777`, waits for the `score` element
and checks that it is a whole number from 1 to 1000. Another URL can be passed as an argument.

## Backup and restore
```bash
docker exec wog-mysql sh -c 'mysqldump -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" --no-tablespaces games' > backup.sql
docker exec -i wog-mysql sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" games' < backup.sql
```
`backup.sql` contains your scores - keep it out of Git.
