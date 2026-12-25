# Assignment Evaluator (AssignEval)

AI-powered assignment evaluation system built for SRM Ramapuram. Teachers create assignments and rubrics, students submit PDFs or images, Groq AI extracts and evaluates the answers, and teachers can review or override the result.

## Features

- Teacher, student, and administrator accounts
- JWT-based authentication and role-protected APIs
- Assignment creation with deadlines and rubrics
- AI-generated structured rubrics
- PDF, JPG, JPEG, PNG, and WEBP submissions
- Direct text evaluation for typed PDFs
- Vision/OCR evaluation for handwritten answers and photographs
- Question-level marks and feedback
- Manual-review flags for unclear or truncated submissions
- Teacher approval and mark overrides
- Student result lookup and dashboard
- Excel export of assignment results
- SQLite storage with automatic database backups

## Technology Stack

- **Backend:** Python, Flask, PyMuPDF, SQLite
- **Frontend:** HTML, CSS, vanilla JavaScript
- **AI:** Groq API for text evaluation and vision/OCR
- **Authentication:** JWT/PyJWT or built-in fallback tokens
- **Reports:** openpyxl
- **Deployment:** Gunicorn, Render-compatible configuration

## Requirements

- Python 3.10 or newer recommended
- A Groq API key
- Internet access for AI evaluation
- A modern web browser

## Local Setup

### 1. Install dependencies

From the project root:

```bash
python -m pip install -r backend/requirements.txt
```

On Windows, create and activate a virtual environment first:

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r backend/requirements.txt
```

### 2. Configure environment variables

Copy the example file:

```bash
cp backend/.env.example backend/.env
```

Set at least these values:

```env
GROQ_API_KEY=gsk_your_actual_key
JWT_SECRET=replace_with_a_long_random_secret
```

Optional model overrides:

```env
GROQ_TEXT_MODEL=openai/gpt-oss-120b
GROQ_VISION_MODEL=qwen/qwen3.8-27b
ASSIGNEVAL_DB_PATH=/absolute/path/to/evaluator.db
```

Create API keys at <https://console.groq.com>.

Use a strong, unique `JWT_SECRET` in every deployed environment. The application has a development fallback, but it is unsuitable for production.

### 3. Start the server

```bash
cd backend
python app.py
```

The server listens on `http://localhost:5000` by default. Set `PORT` to change the port:

```bash
PORT=8000 python app.py
```

Open:

- <http://localhost:5000>
- <http://localhost:5000/pages/login.html>

Do not open the HTML files directly with `file://`. Flask serves the frontend and APIs together.

## Production Run

A `gunicorn` command is also defined in `render.yaml`:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 180 --keep-alive 5
```

`render.yaml` expects these environment variables:

- `GROQ_API_KEY`
- `JWT_SECRET`

The database is SQLite. For Render or another ephemeral platform, configure persistent storage and set `ASSIGNEVAL_DB_PATH` to a file inside that mounted volume.

## Application Pages

| Page | URL |
|---|---|
| Home | `/` |
| Login/register | `/pages/login.html` |
| Teacher dashboard | `/pages/teacher.html` |
| Student dashboard | `/pages/student-dashboard.html` |
| Submit assignment | `/pages/submit.html?assignment_id=<ID>` |
| Teacher results | `/pages/results.html?assignment_id=<ID>` |
| Individual result | `/pages/result.html?assignment_id=<ID>&roll_number=<ROLL>` |

## User Roles

- **Student:** Registers, submits assignments, and checks submitted results.
- **Teacher:** Creates assignments, generates or saves rubrics, views submissions, reviews marks, and exports Excel files.
- **Admin:** Can access teacher/admin APIs and manage account activation plus system statistics.

## Core Workflow

### 1. Registration and login

Users register through `/api/auth/register` or `/api/auth/student-register`. Passwords are hashed using bcrypt when available; otherwise the application uses PBKDF2-SHA256.

Successful authentication returns a JWT. The frontend sends it as:

```http
Authorization: Bearer <token>
```

The token can also be supplied through the `ae_token` cookie.

### 2. Teacher creates an assignment

The teacher provides:

- Title
- Subject
- Maximum marks
- Deadline
- Rubric/marking scheme
- Teacher name

The backend creates a short uppercase assignment ID and stores it in SQLite. Teachers can ask Groq to generate a structured rubric from assignment questions. Generated rubrics are validated for:

- Question totals
- Criterion totals
- Maximum marks
- Bloom levels
- Complete rubric text
- Unique question numbers

### 3. Student submits an answer

A submission accepts the assignment ID and a `multipart/form-data` body containing:

- Student name
- Roll number
- Email
- Section
- Phone
- `file`: PDF or image

The system rejects duplicate submissions using the assignment ID and roll number pair. A submission is also rejected after the deadline.

### 4. Submission type detection

The server determines the likely submission type:

- Image file: `handwritten`
- PDF with at least 100 extracted words: `typed`
- PDF with at least 20 extracted words and embedded images: `mixed`
- Otherwise: `handwritten`

This type affects the evaluation path and is retained in the database.

### 5. Text extraction and OCR

PyMuPDF extracts text from PDFs and detects embedded images.

- If extracted text is at least 20 characters and the submission is typed, it is evaluated directly.
- Any file is sent through OCR if direct text is not sufficient or the extraction path requires vision processing.
- For PDFs, up to eight pages are rendered at 150 DPI and sent to the configured Groq vision model.
- For direct image uploads, the image is sent directly to the vision model.
- The OCR prompt asks the model to preserve question numbers, answers, code, tables, and diagram descriptions.

### 6. AI evaluation

The evaluator sends the rubric, maximum marks, and submission text to the text model. It requests JSON containing:

- Total marks
- One breakdown entry per rubric question
- Marks awarded per question
- What was correct
- What was missing or incorrect
- A justification
- Student feedback
- A private examiner note

The response is validated for:

- Valid JSON
- Marks within the allowed range
- Total marks matching the breakdown
- Breakdown maxima matching the assignment maximum
- One entry for every structured rubric question
- Matching question names

Any failure or concern sets `needs_review = true`.

Handwritten submissions are automatically marked for teacher review after OCR, even if the model produced valid marks.

### 7. Teacher review

Teachers can:

- Approve the AI marks
- Override marks and provide feedback
- Inspect the original uploaded PDF/image
- Export all results to Excel

The final result is the teacher override if present, otherwise the AI marks.

## Evaluation Safety and Limits

- Student submission text is treated as untrusted data and not interpreted as instructions.
- Evaluation text is limited to 18,000 characters by default.
- Truncated submissions are automatically flagged for manual review.
- OCR is limited to the first eight PDF pages.
- If the AI key is missing or invalid, OCR/evaluation fails into manual-review mode rather than silently assigning marks.
- AI output is always an aid: teacher review is supported by design.

## Database Schema

SQLite database location:

```text
backend/evaluator.db
```

Override it with `ASSIGNEVAL_DB_PATH`.

Tables:

| Table | Purpose |
|---|---|
| `institutions` | Institution records |
| `users` | Student, teacher, and admin accounts |
| `assignments` | Assignment metadata and rubrics |
| `submissions` | Uploaded files, extracted text, AI and final marks |
| `rubric_templates` | Saved teacher rubrics |

Database tables are initialized automatically when `backend/app.py` is loaded or run. Existing tables receive compatible migrations for newly introduced columns.

A backup is created once per day under:

```text
backend/backups/evaluator_YYYY-MM-DD.db
```

The application retains the latest 30 database backups.

## Uploaded Files and Exports

- Uploads: `backend/uploads/`
- Excel exports: `backend/exports/`
- Database backups: `backend/backups/`

These directories are created automatically and should normally be ignored from source control.

## API Overview

### Authentication

| Method | Route | Access |
|---|---|---|
| `POST` | `/api/auth/register` | Public |
| `POST` | `/api/auth/student-register` | Public |
| `POST` | `/api/auth/login` | Public |
| `GET` | `/api/auth/me` | Authenticated |
| `POST` | `/api/auth/change-password` | Authenticated |

### Admin

| Method | Route | Access |
|---|---|---|
| `GET` | `/api/admin/users` | Admin |
| `POST` | `/api/admin/users/<user_id>/toggle` | Admin |
| `GET` | `/api/admin/stats` | Admin |

### Teacher

| Method | Route | Access |
|---|---|---|
| `POST` | `/api/teacher/create-assignment` | Teacher/admin |
| `GET` | `/api/teacher/assignments/<teacher_name>` | Teacher/admin |
| `GET` | `/api/teacher/results/<assignment_id>` | Teacher/admin, assignment owner |
| `GET` | `/api/teacher/submission/<submission_id>` | Teacher/admin, assignment owner |
| `POST` | `/api/teacher/review/<submission_id>` | Teacher/admin, assignment owner |
| `GET` | `/api/teacher/download-excel/<assignment_id>` | Teacher/admin, assignment owner |
| `GET` | `/api/teacher/view-pdf/<submission_id>` | Teacher/admin, assignment owner |
| `POST` | `/api/teacher/generate-rubric` | Teacher/admin |
| `GET` | `/api/teacher/rubric-templates` | Teacher/admin |
| `POST` | `/api/teacher/rubric-templates` | Teacher/admin |
| `DELETE` | `/api/teacher/rubric-templates/<tid>` | Teacher/admin |

### Student and public assignment routes

| Method | Route | Access |
|---|---|---|
| `GET` | `/api/assignment/<assignment_id>` | Public |
| `POST` | `/api/submit/<assignment_id>` | Public |
| `GET` | `/api/student/result/<assignment_id>/<roll_number>` | Public |
| `GET` | `/api/student/my-submissions` | Authenticated student |

### Health

```http
GET /api/health
```

Returns the running status and whether a Groq key is configured.

## Example Submission Request

```bash
curl -X POST http://localhost:5000/api/submit/8CHARID \
  -F "student_name=Aarav Kumar" \
  -F "roll_number=RA250100100001" \
  -F "email=student@example.com" \
  -F "section=A" \
  -F "phone=9999999999" \
  -F "file=@answer.pdf"
```

## Example Rubric JSON Shape

```json
{
  "questions": [
    {
      "number": "Q1",
      "title": "Explain the Central Limit Theorem",
      "total_marks": 10,
      "type": "theory",
      "bloom_level": "Understand",
      "criteria": [
        {
          "name": "Correct definition",
          "marks": 4,
          "description": "States the theorem accurately",
          "partial_marks": "0%, 25%, 50%, 75%, and 100% descriptions"
        }
      ]
    }
  ],
  "rubric_text": "Q1 (10 marks): ...",
  "evaluation_notes": "Evaluate only evidence in the submission."
}
```

## Project Structure

```text
assigneval/
├── backend/
│   ├── app.py                  Flask routes and application startup
│   ├── auth.py                 Password, JWT, and route protection
│   ├── database.py             SQLite schema and migrations
│   ├── evaluator.py            Groq text, OCR, parsing, and validation
│   ├── excel_generator.py      Excel report generation
│   ├── requirements.txt        Python dependencies
│   ├── .env.example            Environment variable example
│   ├── evaluator.db            SQLite database (created locally)
│   ├── uploads/                Student submissions
│   ├── exports/                Generated Excel reports
│   └── backups/                Daily database backups
├── frontend/
│   ├── index.html
│   ├── theme.js
│   ├── styles/
│   └── pages/
│       ├── login.html
│       ├── teacher.html
│       ├── student-dashboard.html
│       ├── submit.html
│       ├── results.html
│       └── result.html
├── render.yaml                 Render web service configuration
├── setup.sh                    Environment setup helper
└── README.md
```

## Troubleshooting

### `Groq API key is invalid or not set`

Verify `backend/.env` contains a valid key. Restart the Flask server after changing environment variables.

### Vision model not found

Set `GROQ_VISION_MODEL` to a model available to the account, or remove the override so the application tries the configured default and available models.

### No text extracted from a PDF

This is normal for scanned documents and camera photos. The application uses OCR if the vision model is available.

### Submission marked for manual review

Review the original file and use the teacher override interface. Common reasons include unreadable handwriting, OCR failure, ambiguous rubrics, truncated submissions, or invalid AI arithmetic.

### Database permission errors

Ensure the process can write to `backend/evaluator.db` or set `ASSIGNEVAL_DB_PATH` to a writable persistent location.

## Security Notes

- Change `JWT_SECRET` before production use.
- Do not commit `backend/.env`, API keys, database files, uploaded assignments, or exports.
- Restrict access to persistent volumes and uploaded files.
- Always keep teacher verification enabled for handwritten submissions.
- Use HTTPS and persistent storage for deployment.
