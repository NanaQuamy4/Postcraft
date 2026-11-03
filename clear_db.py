"""One-off: clear all saved designs and projects from posted.db."""
import sqlite3

from config import DATABASE_PATH

conn = sqlite3.connect(DATABASE_PATH)
d_before = conn.execute("SELECT COUNT(*) FROM designs").fetchone()[0]
p_before = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
conn.execute("DELETE FROM designs")
conn.execute("DELETE FROM projects")
conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('designs', 'projects')")
conn.commit()
conn.close()
print(f"Cleared: {d_before} designs, {p_before} projects")
print("Database is empty. Tables remain; agent will recreate rows on new drops.")
