import os
import re
import sqlite3
import pandas as pd
from google import genai
from google.genai import types
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

DB_PATH = r"c:\Users\ani68\Downloads\AI Engineer Assessment\tickets.db"

# Schema info to pass to the LLM
DB_SCHEMA_PROMPT = """
You are a SQL expert translating natural language queries into valid SQLite statements.
The database contains a single table named `tickets` with the following schema:

Table: tickets
Columns:
  - ticket_id (TEXT, Primary Key) e.g., 'TKT-001'
  - created_at (TEXT, formatted as 'YYYY-MM-DD HH:MM:SS') e.g., '2024-02-05 11:14:00'
  - category (TEXT, restricted to: 'Billing', 'Technical', 'General')
  - priority (TEXT, restricted to: 'Low', 'Medium', 'High', 'Critical')
  - status (TEXT, restricted to: 'Open', 'Resolved', 'Escalated')
  - response_time_hrs (REAL, response time in hours, can be NULL)
  - resolution_time_hrs (REAL, resolution time in hours, NULL if ticket is unresolved)
  - agent_id (TEXT, agent identifier) e.g., 'AGT-03'
  - customer_rating (INTEGER, satisfaction rating from 1 to 5, NULL if unresolved)
  - issue_summary (TEXT, description of the problem) e.g., 'Incorrect charge on invoice'

Rules:
1. Return ONLY a valid SQLite SELECT query. Do not wrap it in formatting unless using standard ```sql ``` blocks.
2. Do not use any modification statements (INSERT, UPDATE, DELETE, DROP, CREATE, ALTER).
3. If a ticket is unresolved, its status is NOT 'Resolved' (it's either 'Open' or 'Escalated'), and customer_rating and resolution_time_hrs are NULL.
4. For temporal queries, remember SQLite stores dates as TEXT. Use standard SQLite date/time functions or simple comparisons. The dataset spans Jan 2024 to March 2024. The 'current time' or 'latest ticket' timestamp in the dataset is '2024-03-30 18:06:00'.
5. If the query cannot be answered by the database, return a single comment explaining why, e.g. '-- Cannot answer this question'.
"""

def get_gemini_client():
    """Returns a GenAI client if GEMINI_API_KEY is configured, else None."""
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key and api_key.strip() and not api_key.startswith("your_"):
        try:
            return genai.Client(api_key=api_key)
        except Exception as e:
            print(f"[Query Engine] Error creating Gemini client: {e}")
            return None
    return None

def is_safe_sql(sql_query: str) -> bool:
    """Verifies the query is read-only SELECT and contains no destructive SQL commands."""
    clean_sql = sql_query.strip().upper()
    # Remove comments
    clean_sql = re.sub(r'--.*$', '', clean_sql, flags=re.MULTILINE)
    clean_sql = re.sub(r'/\*.*?\*/', '', clean_sql, flags=re.DOTALL)
    
    # Must be a SELECT or WITH statement
    if not (clean_sql.startswith("SELECT") or clean_sql.startswith("WITH") or clean_sql.startswith("PRAGMA")):
        return False
        
    # Forbidden keywords to prevent database modifications
    forbidden = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "CREATE", "REPLACE", "INTO", "TRUNCATE", "RENAME", "EXEC"]
    tokens = re.findall(r'\b[A-Z]+\b', clean_sql)
    for keyword in forbidden:
        if keyword in tokens:
            return False
            
    return True

def run_query_on_db(sql_query: str) -> list:
    """Executes SQL query in read-only mode against the SQLite database."""
    if not is_safe_sql(sql_query):
        raise ValueError("SQL Query safety check failed. Only SELECT statements are allowed.")
        
    # Open SQLite connection in read-only mode
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cursor = conn.cursor()
        cursor.execute(sql_query)
        columns = [col[0] for col in cursor.description]
        rows = cursor.fetchall()
        result = [dict(zip(columns, row)) for row in rows]
        return result
    finally:
        conn.close()

def mock_nl_to_sql(nl_query: str) -> str:
    """Fallback rule-based parser for common queries if Gemini API is not configured."""
    q = nl_query.lower()
    
    # 1. "How many tickets are currently open?"
    if "how many" in q and "open" in q:
        return "SELECT COUNT(*) as open_tickets_count FROM tickets WHERE status = 'Open';"
        
    # 2. "Which agent resolved the most tickets this month?" / "resolved the most"
    if "agent" in q and "resolved" in q and "most" in q:
        return """
            SELECT agent_id, COUNT(*) as resolved_count 
            FROM tickets 
            WHERE status = 'Resolved' 
            GROUP BY agent_id 
            ORDER BY resolved_count DESC 
            LIMIT 1;
        """
        
    # 3. "Show me all Critical tickets not resolved within 12 hours."
    if "critical" in q and "12" in q and ("not resolved" in q or "unresolved" in q or "resolution" in q):
        return """
            SELECT ticket_id, created_at, category, priority, status, resolution_time_hrs, agent_id, issue_summary
            FROM tickets
            WHERE priority = 'Critical' 
              AND (status IN ('Open', 'Escalated') OR resolution_time_hrs > 12);
        """
        
    # 4. "What is the average customer rating for Technical category tickets?"
    if "average" in q and "rating" in q and "technical" in q:
        return "SELECT AVG(customer_rating) as avg_rating FROM tickets WHERE category = 'Technical';"
        
    # 5. "How many tickets are critical?"
    if "how many" in q and "critical" in q:
        return "SELECT COUNT(*) as critical_count FROM tickets WHERE priority = 'Critical';"
        
    # 6. "What is the total number of tickets?"
    if "total" in q and "tickets" in q:
        return "SELECT COUNT(*) as total_count FROM tickets;"

    # 7. "Average resolution time by priority"
    if "average" in q and "resolution" in q and "priority" in q:
        return "SELECT priority, AVG(resolution_time_hrs) as avg_res_time FROM tickets WHERE status = 'Resolved' GROUP BY priority;"

    # Default fallback: Select a sample of tickets
    return "SELECT ticket_id, category, priority, status, issue_summary FROM tickets LIMIT 5;"

def clean_sql_output(llm_output: str) -> str:
    """Extracts SQL from LLM code fences."""
    # Find anything inside ```sql ... ```
    match = re.search(r'```sql\s*(.*?)\s*```', llm_output, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    
    # Or generic code fences ``` ... ```
    match = re.search(r'```\s*(.*?)\s*```', llm_output, re.DOTALL)
    if match:
        return match.group(1).strip()
        
    return llm_output.strip()

def process_query(nl_query: str) -> dict:
    """
    Translates natural language to SQL using Gemini (or fallback), executes it, and summarizes the results.
    """
    client = get_gemini_client()
    sql_query = ""
    is_mock = True
    llm_error = None
    
    if client:
        try:
            print(f"[Query Engine] Querying Gemini for text-to-SQL: '{nl_query}'")
            prompt = f"{DB_SCHEMA_PROMPT}\n\nNatural Language Query: {nl_query}\n\nSQL Output:"
            
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.0,  # Zero temperature for deterministic SQL generation
                )
            )
            sql_query = clean_sql_output(response.text)
            is_mock = False
        except Exception as e:
            llm_error = str(e)
            print(f"[Query Engine] Gemini SQL generation failed: {e}. Falling back to mock solver.")
            sql_query = mock_nl_to_sql(nl_query)
    else:
        print("[Query Engine] Gemini API Key not configured. Using rule-based mock SQL generator.")
        sql_query = mock_nl_to_sql(nl_query)

    # Execute SQL Query on SQLite DB
    try:
        results = run_query_on_db(sql_query)
        sql_error = None
    except Exception as e:
        results = []
        sql_error = str(e)
        print(f"[Query Engine] SQL Execution failed: {e}")

    # Generate conversational summary response
    conversational_answer = ""
    if client and not sql_error and not is_mock:
        try:
            print("[Query Engine] Querying Gemini to generate conversational summary...")
            summary_prompt = f"""
            You are a helpful customer support operations analyst. 
            A user asked the following question: "{nl_query}"
            
            To answer, we ran the SQL query: "{sql_query}"
            And got the following raw results from the database:
            {results[:10]} (total rows: {len(results)})
            
            Please write a concise, conversational answer based ONLY on these facts. 
            Do not make up facts. Keep it professional and clear.
            """
            
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=summary_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3
                )
            )
            conversational_answer = response.text.strip()
        except Exception as e:
            print(f"[Query Engine] Gemini summary generation failed: {e}")
            conversational_answer = f"Found {len(results)} matches in the database."
    else:
        # Static templates for common queries in fallback mode
        q = nl_query.lower()
        if "how many" in q and "open" in q:
            val = results[0].get('open_tickets_count') if results else 0
            conversational_answer = f"There are currently {val} open tickets in the database. (Note: Running in local offline/fallback mode. Configure GEMINI_API_KEY for real-time AI capabilities)."
        elif "agent" in q and "resolved" in q and "most" in q:
            agent = results[0].get('agent_id') if results else "Unknown"
            cnt = results[0].get('resolved_count') if results else 0
            conversational_answer = f"Agent {agent} resolved the most tickets, with a total of {cnt} resolved tickets. (Note: Running in offline/fallback mode)."
        elif "average" in q and "rating" in q and "technical" in q:
            rating = results[0].get('avg_rating') if results else 0
            conversational_answer = f"The average customer rating for Technical category tickets is {rating:.2f} stars. (Note: Running in offline/fallback mode)."
        else:
            conversational_answer = f"Found {len(results)} records in the database. Set your GEMINI_API_KEY environment variable to get detailed natural language insights."

    return {
        "query": nl_query,
        "sql": sql_query,
        "results": results,
        "answer": conversational_answer,
        "is_mock": is_mock,
        "llm_error": llm_error,
        "sql_error": sql_error
    }

if __name__ == '__main__':
    # Test queries
    print("Testing offline/fallback mode query:")
    res = process_query("How many tickets are currently open?")
    print("SQL:", res['sql'])
    print("Answer:", res['answer'])
