import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import sqlite3

from db_loader import load_csv_to_db
from query_engine import process_query
from anomaly_detector import detect_anomalies

# Paths
WORKSPACE_DIR = r"c:\Users\ani68\Downloads\AI Engineer Assessment"
CSV_PATH = os.path.join(WORKSPACE_DIR, "support_tickets.csv")
DB_PATH = os.path.join(WORKSPACE_DIR, "tickets.db")
STATIC_DIR = os.path.join(WORKSPACE_DIR, "static")

# Ensure static files directory exists
os.makedirs(STATIC_DIR, exist_ok=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Ingest CSV into DB automatically
    print("[FastAPI] Running startup tasks...")
    load_csv_to_db(CSV_PATH, DB_PATH, force=False)
    yield
    # Shutdown: Cleanup if needed
    print("[FastAPI] Running shutdown tasks...")

app = FastAPI(
    title="Customer Support Ticket Analyzer API",
    description="An end-to-end AI system providing SQL queries from Natural Language and Anomaly Detection.",
    version="1.0.0",
    lifespan=lifespan
)

# Request schema for Natural Language Queries
class QueryRequest(BaseModel):
    query: str

@app.get("/health")
def health_check():
    """Returns the operational status of the database and LLM pipeline."""
    db_status = "Not Connected"
    row_count = 0
    
    # Check SQLite connection
    if os.path.exists(DB_PATH):
        try:
            with sqlite3.connect(DB_PATH) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM tickets")
                row_count = cursor.fetchone()[0]
                db_status = "Connected & Healthy"
        except Exception as e:
            db_status = f"Error: {e}"
    else:
        db_status = "Database file missing"

    # Check Gemini LLM configuration
    api_key = os.getenv("GEMINI_API_KEY")
    llm_status = "AI Mode Active (Gemini)" if (api_key and api_key.strip() and not api_key.startswith("your_")) else "Offline Fallback Mode Active (Mock SQL Engine)"
    
    return {
        "status": "Healthy",
        "database": {
            "status": db_status,
            "total_tickets": row_count
        },
        "llm_configuration": {
            "status": llm_status,
            "engine": "google-genai"
        }
    }

@app.post("/api/query")
def run_nl_query(payload: QueryRequest):
    """Processes natural language query, translates to SQL, runs it, and returns a summary."""
    if not payload.query or not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query string cannot be empty.")
        
    try:
        response_data = process_query(payload.query)
        return response_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query processing failed: {e}")

@app.get("/api/anomalies")
def get_flagged_anomalies():
    """Detects and returns all flagged anomalies in the database."""
    try:
        anomalies_df = detect_anomalies(DB_PATH)
        if anomalies_df.empty:
            return []
        
        records = anomalies_df.to_dict(orient="records")
        
        import math
        import pandas as pd
        cleaned_records = []
        for r in records:
            cleaned_row = {}
            for k, v in r.items():
                if pd.isna(v) or (isinstance(v, float) and math.isnan(v)):
                    cleaned_row[k] = None
                else:
                    cleaned_row[k] = v
            cleaned_records.append(cleaned_row)
            
        return cleaned_records
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Anomaly detection failed: {e}")

@app.get("/api/metrics")
def get_system_metrics():
    """Helper endpoint to calculate general ticket statistics for the UI dashboard."""
    if not os.path.exists(DB_PATH):
        raise HTTPException(status_code=503, detail="Database not initialized yet.")
        
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # General counts
            cursor.execute("SELECT COUNT(*) FROM tickets")
            total = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM tickets WHERE status = 'Resolved'")
            resolved = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM tickets WHERE status = 'Open'")
            open_count = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM tickets WHERE status = 'Escalated'")
            escalated = cursor.fetchone()[0]
            
            # Avg rating for resolved tickets
            cursor.execute("SELECT AVG(customer_rating) FROM tickets WHERE status = 'Resolved' AND customer_rating IS NOT NULL")
            avg_rating = cursor.fetchone()[0]
            
            # Category distribution
            cursor.execute("SELECT category, COUNT(*) as count FROM tickets GROUP BY category")
            category_dist = {row["category"]: row["count"] for row in cursor.fetchall()}
            
            # Priority distribution
            cursor.execute("SELECT priority, COUNT(*) as count FROM tickets GROUP BY priority")
            priority_dist = {row["priority"]: row["count"] for row in cursor.fetchall()}
            
        # Detect anomalies count
        anomalies_df = detect_anomalies(DB_PATH)
        anomalies_count = len(anomalies_df) if not anomalies_df.empty else 0
        
        return {
            "total_tickets": total,
            "status_counts": {
                "resolved": resolved,
                "open": open_count,
                "escalated": escalated
            },
            "avg_customer_rating": round(avg_rating, 2) if avg_rating else 0.0,
            "anomalies_count": anomalies_count,
            "category_distribution": category_dist,
            "priority_distribution": priority_dist
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch metrics: {e}")

def pd_notnull_or_none(df):
    """Helper to check not null, handles pandas NaN conversion."""
    import pandas as pd
    return pd.notnull(df)

# Serve static dashboard files
# We mount static files at '/static' and return index.html for root path '/'
@app.get("/")
def read_root():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {
        "message": "FastAPI server running. Create 'static/index.html' to access the frontend dashboard.",
        "api_docs": "/docs",
        "health": "/health"
    }

# Mount the static directory
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

if __name__ == '__main__':
    import uvicorn
    # Start uvicorn server on localhost:8001 (or env variable PORT)
    port = int(os.getenv("PORT", 8001))
    uvicorn.run("main:app", host="127.0.0.1", port=port, reload=True)
