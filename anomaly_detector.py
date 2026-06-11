import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime

def detect_anomalies(db_path: str) -> pd.DataFrame:
    """
    Analyzes tickets in the database and returns a DataFrame of detected anomalies with detailed reasons.
    """
    try:
        with sqlite3.connect(db_path) as conn:
            # Load all tickets into a pandas DataFrame
            df = pd.read_sql_query("SELECT * FROM tickets", conn)
            
        if df.empty:
            return pd.DataFrame()
            
        # Parse datetime strings
        df['created_at_dt'] = pd.to_datetime(df['created_at'])
        
        # Determine the snapshot time of the dataset (max creation time in the database)
        snapshot_time = df['created_at_dt'].max()
        print(f"[Anomaly Detector] Dataset snapshot time computed as: {snapshot_time}")
        
        anomalies = []

        # --- 1. Statistical Anomaly Detection (IQR on resolution time) ---
        # Group by category and priority to calculate IQR and thresholds
        groups = df.groupby(['category', 'priority'])
        
        for (cat, prio), group in groups:
            # Filter resolved tickets in this group
            resolved = group[group['status'] == 'Resolved'].copy()
            if len(resolved) < 5:
                # Not enough data points in this group to do statistical analysis reliably, skip or use fallback
                continue
                
            q1 = resolved['resolution_time_hrs'].quantile(0.25)
            q3 = resolved['resolution_time_hrs'].quantile(0.75)
            iqr = q3 - q1
            # Standard IQR threshold is Q3 + 1.5 * IQR. Enforce a minimum threshold of 12.0 hours.
            threshold = max(q3 + 1.5 * iqr, 12.0)
            
            # Find tickets exceeding this threshold
            outliers = resolved[resolved['resolution_time_hrs'] > threshold]
            for _, row in outliers.iterrows():
                anomalies.append({
                    'ticket_id': row['ticket_id'],
                    'created_at': row['created_at'],
                    'category': row['category'],
                    'priority': row['priority'],
                    'status': row['status'],
                    'response_time_hrs': row['response_time_hrs'],
                    'resolution_time_hrs': row['resolution_time_hrs'],
                    'agent_id': row['agent_id'],
                    'customer_rating': row['customer_rating'],
                    'issue_summary': row['issue_summary'],
                    'anomaly_type': 'Statistical Outlier',
                    'anomaly_reason': f"Resolution time ({row['resolution_time_hrs']:.1f} hrs) is exceptionally high for {cat} - {prio} (threshold: {threshold:.1f} hrs, IQR: {iqr:.1f} hrs)."
                })

        # --- 2. Rule-Based Anomaly Detection (SLA breaches) ---
        # "Unresolved high-priority tickets older than 24 hours"
        unresolved_high = df[
            (df['status'].isin(['Open', 'Escalated'])) &
            (df['priority'].isin(['High', 'Critical']))
        ].copy()
        
        for _, row in unresolved_high.iterrows():
            age_hrs = (snapshot_time - row['created_at_dt']).total_seconds() / 3600.0
            if age_hrs > 24.0:
                anomalies.append({
                    'ticket_id': row['ticket_id'],
                    'created_at': row['created_at'],
                    'category': row['category'],
                    'priority': row['priority'],
                    'status': row['status'],
                    'response_time_hrs': row['response_time_hrs'],
                    'resolution_time_hrs': row['resolution_time_hrs'],
                    'agent_id': row['agent_id'],
                    'customer_rating': row['customer_rating'],
                    'issue_summary': row['issue_summary'],
                    'anomaly_type': 'SLA Breach',
                    'anomaly_reason': f"Unresolved {row['priority']} ticket is older than 24 hours (current age: {age_hrs:.1f} hrs, created: {row['created_at']})."
                })
                
        # --- 3. Additional Anomaly Detection: Abnormally High Response Times ---
        # Response time longer than 12 hours for critical/high, or 24 hours for others
        long_response = df[df['response_time_hrs'] > 24.0].copy()
        for _, row in long_response.iterrows():
            anomalies.append({
                'ticket_id': row['ticket_id'],
                'created_at': row['created_at'],
                'category': row['category'],
                'priority': row['priority'],
                'status': row['status'],
                'response_time_hrs': row['response_time_hrs'],
                'resolution_time_hrs': row['resolution_time_hrs'],
                'agent_id': row['agent_id'],
                'customer_rating': row['customer_rating'],
                'issue_summary': row['issue_summary'],
                'anomaly_type': 'Response Delay',
                'anomaly_reason': f"Initial response time ({row['response_time_hrs']:.1f} hrs) exceeded the acceptable 24-hour limit."
            })
            
        anomalies_df = pd.DataFrame(anomalies)
        
        # De-duplicate: a ticket might be flagged by multiple rules. Group by ticket_id and concatenate reasons if so.
        if not anomalies_df.empty:
            # We want to merge rows with same ticket_id
            # Aggregate anomaly_reason with '; ', and pick the first for other columns
            agg_funcs = {col: 'first' for col in anomalies_df.columns if col not in ['ticket_id', 'anomaly_reason', 'anomaly_type']}
            agg_funcs['anomaly_reason'] = lambda x: '; '.join(x.unique())
            agg_funcs['anomaly_type'] = lambda x: ', '.join(x.unique())
            
            anomalies_df = anomalies_df.groupby('ticket_id', as_index=False).agg(agg_funcs)
            
        return anomalies_df
        
    except Exception as e:
        print(f"[Anomaly Detector] Error detecting anomalies: {e}")
        return pd.DataFrame()

if __name__ == '__main__':
    db_file = r"c:\Users\ani68\Downloads\AI Engineer Assessment\tickets.db"
    anoms = detect_anomalies(db_file)
    print(f"Detected {len(anoms)} total unique anomalies.")
    if not anoms.empty:
        print("Sample anomaly:")
        print(anoms.iloc[0].to_dict())
