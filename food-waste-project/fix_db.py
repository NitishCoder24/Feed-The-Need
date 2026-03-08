import sqlite3
import os

# Get the absolute path to the database file
basedir = os.path.abspath(os.path.dirname(__file__))
db_path = os.path.join(basedir, 'database.db')

if os.path.exists(db_path):
    print(f"Connecting to database at: {db_path}")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # SQL command to add the missing column
        cursor.execute("ALTER TABLE user ADD COLUMN contact_details VARCHAR(100)")
        conn.commit()
        print("Success! Added 'contact_details' column to the 'user' table.")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("Column 'contact_details' already exists. No changes needed.")
        else:
            print(f"Error: {e}")
    finally:
        conn.close()
else:
    print("Database file not found. Run app.py first to create it.")
