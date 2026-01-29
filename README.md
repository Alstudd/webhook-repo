# Webhook & UI (`webhook-repo`)

This repository contains the **Flask webhook receiver**, **MongoDB integration**, and a **minimal UI** that polls for the latest GitHub activity every 15 seconds.

It implements this flow:

> GitHub repo (**`action-repo`**) → GitHub Actions → **Flask webhook** → MongoDB → UI (polling)

---

## 1. Data model (MongoDB)

Each event is stored in a single MongoDB collection with the following fields:

- **`_id`**: MongoDB ObjectID (automatic)
- **`request_id`** (`string`): commit SHA for pushes, PR ID for pull requests / merges
- **`author`** (`string`): GitHub user who triggered the action
- **`action`** (`string`): one of `"PUSH"`, `"PULL_REQUEST"`, `"MERGE"`
- **`from_branch`** (`string`): source branch (for PR / MERGE)
- **`to_branch`** (`string`): target branch (for PUSH / PR / MERGE)
- **`timestamp`** (`string(datetime)`): ISO‑8601 UTC string, e.g. `2026-01-29T10:15:30Z`
- **`received_at`** (`datetime`): server-side insert time (for debugging only)

`timestamp` is kept as a string (as requested) but always normalised to ISO‑8601 UTC.  
This ensures consistent ordering and easier display in the UI.

---

## 2. Configuration

Environment variables:

- **`MONGODB_URI`** – default: `mongodb://localhost:27017`
- **`MONGODB_DB_NAME`** – default: `main_db`
- **`MONGODB_COLLECTION_NAME`** – default: `events`
- **`PORT`** – port for Flask `app.run`, default: `5000`

You can optionally create a `.env` file (copy from `.env.example`):

```bash
cp .env.example .env
# Then edit .env with your actual values
```

The app automatically loads `.env` using `python-dotenv` (already in `requirements.txt`). Example `.env`:

```bash
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=main_db
MONGODB_COLLECTION_NAME=events
PORT=5000
```

**⚠️ Important**: Never commit `.env` to version control! It's already in `.gitignore`.

---

## 3. Running locally

### 3.1. Install dependencies

Assuming **Python 3.11+**:

```bash
cd webhook-repo
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Make sure MongoDB is running:

- **Local MongoDB**: e.g. `brew services start mongodb-community` on macOS, or
- **MongoDB Atlas**: create a cluster and use its connection string in `MONGODB_URI`.

### 3.2. Start the Flask app

```bash
export MONGODB_URI="mongodb://localhost:27017"
export MONGODB_DB_NAME="main_db"
export MONGODB_COLLECTION_NAME="events"
export FLASK_APP="app:create_app"
flask run --host=0.0.0.0 --port=5000
```

Or simply:

```bash
python app.py
```

The UI is now available at `http://localhost:5000/`.

---

## 4. Endpoints

- **`GET /`**
  - Serves the HTML UI (`templates/index.html`).
  - UI polls the API every **15 seconds** and also supports a manual **“Refresh now”** button.

- **`POST /webhook/github`**
  - Receives JSON payloads from the GitHub Action in `action-repo`.
  - Validates required fields and normalises `timestamp` to ISO‑8601 UTC.
  - Stores the document in MongoDB.

- **`GET /api/events`**
  - Returns recent events in the form:

    ```json
    {
      "events": [ /* newest first */ ]
    }
    ```

  - Query parameters:
    - **`since`** – ISO‑8601 timestamp. If provided, only events with `timestamp` **strictly greater than** this are returned (no duplicates outside the refresh window).
    - **`limit`** – max number of events (default `20`, max `100`).

---

## 5. UI behaviour (15‑second polling + de‑duplication)

- JavaScript in `static/main.js`:
  - Keeps a `lastTimestamp` of the newest event it has seen.
  - Sends `since=<lastTimestamp>` on each request so the backend only returns **new** events.
  - Tracks a set of `request_id`s and **skips** any duplicates that somehow arrive again.
  - Formats messages exactly as required:
    - **PUSH**: `{author} pushed to {to_branch} on {timestamp}`
    - **PULL_REQUEST**: `{author} submitted a pull request from {from_branch} to {to_branch} on {timestamp}`
    - **MERGE**: `{author} merged branch {from_branch} to {to_branch} on {timestamp}`

This combination ensures:

- No already-displayed data is shown again after the time window.
- Date/time formatting remains correct and consistent.

---

## 6. Connecting `action-repo` and `webhook-repo`

1. Start the Flask app and expose it publicly:
   - During development use a tool such as `ngrok`:
     ```bash
     ngrok http 5000
     ```
   - Note the HTTPS URL, e.g. `https://xyz.ngrok.io`.
2. In the **`action-repo`** GitHub repository:
   - Add a repository secret **`WEBHOOK_URL`** with value `https://xyz.ngrok.io/webhook/github`.
3. Push to `action-repo` or open/update/merge a PR.
   - The **GitHub Actions workflow** posts a normalised payload to `/webhook/github`.
   - This app writes the event to MongoDB and the UI shows it on the next poll (max 15 seconds).

---
