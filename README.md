# Quantum SLA - AI Customer Support Ticket Analyzer

Quantum SLA is an end-to-end AI-powered support ticket analysis platform. It automatically ingests customer support tickets from a CSV file, populates a local database, runs statistical anomaly detection to identify SLA breaches, translates natural language questions into valid SQL queries using Google Gemini, and visualizes all insights in a premium, glassmorphic web dashboard.

---

## 🌟 Key Features

1. **Automated Data Ingestion:** Automatically parses and standardizes `support_tickets.csv` into a structured SQLite database on startup, adding optimized indexes for rapid querying.
2. **AI-Powered Natural Language Interface:** Evaluates natural language queries (e.g., *"How many critical tickets are unresolved?"*), translates them to SQLite statements via Google Gemini, executes the SQL safely in a read-only transaction, and generates a conversational summary of the results.
3. **Double-Engine Anomaly Detection:**
   - **Statistical Outliers:** Groups resolved tickets by category and priority and calculates the Interquartile Range (IQR) of resolution times. Outliers exceeding `Q3 + 1.5 * IQR` are flagged.
   - **Rule-Based SLA Breaches:** Flags high-priority or critical tickets still unresolved (`Open` or `Escalated`) older than 24 hours relative to the dataset's snapshot time.
   - **Response Delays:** Flags any tickets where the first response time exceeds 24 hours.
4. **FastAPI REST API:** Exposes clean, structured JSON endpoints for health, metrics, anomalies, and queries.
5. **Premium Web Dashboard:** Features an interactive query console, real-time metric counters, and a searchable/filterable anomalies registry.

---

## 🛠️ Architecture Overview

The application is structured into modular layers:

```
c:\Users\ani68\Downloads\AI Engineer Assessment\
├── main.py                     # Application entry point (FastAPI Web Server)
├── db_loader.py                # CSV-to-SQLite database loading pipeline
├── query_engine.py             # Google Gemini Text-to-SQL & conversational answers
├── anomaly_detector.py         # Statistical (IQR) and SLA breach algorithms
├── requirements.txt            # Python dependencies list
├── .env.template               # Template for setting API credentials
└── static/                     # Frontend UI dashboard assets
    ├── index.html              # Dashboard markup
    ├── index.css               # Modern glassmorphism styling
    └── index.js                # UI state management & API interaction
```

---

## 🚀 Setup & Installation

### Prerequisites
- Python 3.10+ (Developed and verified on Python 3.13.1)
- Internet connection (to download libraries and communicate with the Gemini API)

### 1. Install Dependencies
In your command terminal, navigate to the project directory and run:
```bash
pip install -r requirements.txt
```

### 2. Configure Credentials (Optional but Recommended)
Copy the environment template and name it `.env`:
```bash
copy .env.template .env
```
Open `.env` and add your **Google Gemini API Key**:
```env
GEMINI_API_KEY=AIzaSy...
```
*Note: If no API key is set, the system will start in **Offline Fallback Mode**. In this mode, the system uses a rule-based parser to answer the sample queries. For full AI text-to-sql capabilities, an API key is required.*

### 3. Start the Server (Single Command)
Run the application using:
```bash
python main.py
```
Or with Uvicorn:
```bash
uvicorn main:app --reload
```

The database loader will automatically run on startup and load the 500 support tickets into `tickets.db`.

### 4. Open the Web Dashboard
Open your browser and navigate to:
```
http://127.0.0.1:8001
```

---

## 📡 API Endpoints

- **`GET /health`**
  Returns database connection health, row counts, and LLM configuration status.
- **`GET /api/metrics`**
  Computes global support metrics (total tickets, resolved rate, average ratings, distributions).
- **`GET /api/anomalies`**
  Runs anomaly algorithms and returns the list of flagged tickets.
- **`POST /api/query`**
  Accepts a JSON body `{ "query": "..." }`, translates it to SQL, runs it, and returns a natural language answer and raw rows.

---

## 💬 Sample AI Queries & Outputs

### Example 1: Ticket Status Counts
*   **NL Query:** *"How many tickets are currently open?"*
*   **Generated SQL:**
    ```sql
    SELECT COUNT(*) as open_tickets_count FROM tickets WHERE status = 'Open';
    ```
*   **AI Answer:** *"There are currently 111 open tickets in the database."*

### Example 2: Team Performance
*   **NL Query:** *"Which agent resolved the most tickets?"*
*   **Generated SQL:**
    ```sql
    SELECT agent_id, COUNT(*) as resolved_count 
    FROM tickets 
    WHERE status = 'Resolved' 
    GROUP BY agent_id 
    ORDER BY resolved_count DESC 
    LIMIT 1;
    ```
*   **AI Answer:** *"Agent AGT-09 resolved the most tickets, with a total of 56 resolved tickets."*

### Example 3: Customer Satisfaction
*   **NL Query:** *"What is the average customer rating for Technical category tickets?"*
*   **Generated SQL:**
    ```sql
    SELECT AVG(customer_rating) as avg_rating FROM tickets WHERE category = 'Technical';
    ```
*   **AI Answer:** *"The average customer rating for Technical category tickets is 3.51 stars out of 5."*

---

## ⚠️ Known Limitations & Assumptions

1. **Chronological Snapshot Time:** Because this dataset is a static historical CSV from early 2024, calculating "unresolved tickets older than 24 hours" relative to `datetime.now()` would flag *all* unresolved tickets. To make SLA checks realistic, the system dynamically calculates the **latest timestamp present in the database** (e.g., `2024-03-30 18:06:00`) as the snapshot time and evaluates age relative to it.
2. **SQL Injection Safety:** To secure the SQLite database, all generated queries are parsed and checked. Only `SELECT` statements are allowed, and SQL modification keywords (`DROP`, `DELETE`, `UPDATE`, `INSERT`, etc.) are actively blocked. Furthermore, SQLite connection instances are opened in **read-only mode (`mode=ro`)** to enforce database safety at the system level.
3. **Rate Limits:** The free tier Gemini API has rate limits. In case of API failures, the backend automatically reports the error and falls back to mock resolvers to ensure the app remains functional.
