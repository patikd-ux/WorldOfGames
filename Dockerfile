# Score service of World of Games (Flask). The same image also runs the DB migrations.
FROM python:3.14-slim

WORKDIR /app

# Install dependencies first, so this layer is cached when only the code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only the files the score service and the migrations need
COPY Utils.py Score.py Database.py MainScores.py alembic.ini ./
COPY templates/ templates/
COPY migrations/ migrations/

# The score lives in MySQL (connection settings come from the environment, see
# docker-compose.yml). No score file and no password are stored in the image.

# Leaderboard file path. Not created in the image: a missing file means "no players yet".
ENV WOG_PLAYER_SCORES_FILE=/PlayerScores.json

# Internal port of the service (PORT in MainScores.py); mapped to 8777 on the host
EXPOSE 5000

# Run as a regular user, not root
RUN useradd --no-create-home wog
USER wog

CMD ["python", "MainScores.py"]
