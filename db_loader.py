import os
import sqlite3
import pandas as pd

def load_csv_to_db(csv_path: str, db_path: str, force: bool = False) -> bool:
    """
    Ingests support_tickets.csv into a local SQLite database if it doesn't exist or if force=True.
    """
    if os.path.exists(db_path) and not force:
        print(f"[DB Loader] Database already exists at {db_path}. Skipping ingestion.")
        # Verify row count
        try:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM tickets")
                count = cursor.fetchone()[0]
                print(f"[DB Loader] Database verified. Current row count: {count}")
                return True
        except Exception as e:
            print(f"[DB Loader] Database verification failed: {e}. Re-ingesting...")
            # Fall through to recreate

    if not os.path.exists(csv_path):
        print(f"[DB Loader] Error: CSV file not found at {csv_path}")
        return False

    print(f"[DB Loader] Ingesting CSV from {csv_path} to SQLite DB at {db_path}...")
    try:
        # Load CSV using pandas
        df = pd.read_csv(csv_path)
        
        # Clean column names to match standard Python/SQL naming (strip spaces)
        df.columns = [col.strip() for col in df.columns]
        
        # Convert created_at to standard datetime format string (YYYY-MM-DD HH:MM:SS)
        df['created_at'] = pd.to_datetime(df['created_at']).dt.strftime('%Y-%m-%d %H:%M:%S')
        
        # Ensure numerical values are correctly typed or NaN/None
        df['response_time_hrs'] = pd.to_numeric(df['response_time_hrs'], errors='coerce')
        df['resolution_time_hrs'] = pd.to_numeric(df['resolution_time_hrs'], errors='coerce')
        df['customer_rating'] = pd.to_numeric(df['customer_rating'], errors='coerce')
        
        # Replace pandas NaN with None so SQLite inserts them as NULL
        df = df.where(pd.notnull(df), None)
        
        # Establish connection to SQLite database
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            
            # Drop the table if it exists
            cursor.execute("DROP TABLE IF EXISTS tickets")
            
            # Create the table schema
            cursor.execute("""
                CREATE TABLE tickets (
                    ticket_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    response_time_hrs REAL,
                    resolution_time_hrs REAL,
                    agent_id TEXT NOT NULL,
                    customer_rating INTEGER,
                    issue_summary TEXT NOT NULL
                )
            """)
            
            # Insert data into sqlite
            df.to_sql('tickets', conn, if_exists='append', index=False)
            
            # Verify data
            cursor.execute("SELECT COUNT(*) FROM tickets")
            row_count = cursor.fetchone()[0]
            print(f"[DB Loader] Successfully loaded {row_count} rows into the 'tickets' table.")
            
            # Add an index on category, priority, and status for optimized query performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_category ON tickets(category)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_priority ON tickets(priority)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_status ON tickets(status)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_created_at ON tickets(created_at)")
            
            conn.commit()
            
        return True
    except Exception as e:
        print(f"[DB Loader] Ingestion failed with error: {e}")
        return False

if __name__ == '__main__':
    csv_file = r"c:\Users\ani68\Downloads\AI Engineer Assessment\support_tickets.csv"
    db_file = r"c:\Users\ani68\Downloads\AI Engineer Assessment\tickets.db"
    load_csv_to_db(csv_file, db_file, force=True)
