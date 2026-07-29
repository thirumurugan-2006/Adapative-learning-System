import sqlite3
import os
import logging
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from config import DATABASE_FOLDER, PROGRESS_FILE

logger = logging.getLogger(__name__)
DB_PATH = os.path.join(DATABASE_FOLDER, "learning.db")

def get_db_connection():
    """Create a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize the database tables if they do not exist."""
    logger.info("Initializing SQLite database...")
    os.makedirs(DATABASE_FOLDER, exist_ok=True)
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Enable foreign keys
    cursor.execute("PRAGMA foreign_keys = ON;")
    
    # Students Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
    """)
    
    # Assessments Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            overall_score REAL NOT NULL,
            accuracy_percentage REAL NOT NULL,
            date_taken TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id)
        );
    """)
    
    # Concept Scores Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS concept_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assessment_id INTEGER NOT NULL,
            concept_name TEXT NOT NULL,
            status TEXT NOT NULL, -- 'Correct' | 'Incorrect' | 'Partial'
            marks REAL NOT NULL, -- out of 10
            confidence_score REAL NOT NULL,
            student_answer TEXT,
            correct_answer TEXT,
            explanation TEXT,
            FOREIGN KEY (assessment_id) REFERENCES assessments(id) ON DELETE CASCADE
        );
    """)
    
    # Weak Topics Table (keeps state of weak topics)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS weak_topics (
            concept_name TEXT PRIMARY KEY,
            is_completed INTEGER DEFAULT 0, -- 0 = Not completed, 1 = Completed
            last_studied TIMESTAMP,
            weakness_score REAL NOT NULL,
            confidence_score REAL NOT NULL,
            reason TEXT,
            common_mistakes TEXT,
            missing_prerequisites TEXT,
            important_keywords TEXT,
            important_formulas TEXT,
            real_world_examples TEXT,
            revision_checklist TEXT,
            estimated_study_time TEXT,
            notes TEXT
        );
    """)
    
    # Insert default student if empty
    cursor.execute("SELECT COUNT(*) FROM students")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO students (name) VALUES ('Default Student')")
        
    conn.commit()
    conn.close()
    logger.info("Database initialized successfully.")

# Run init_db on module load
init_db()

def get_default_student_id() -> int:
    """Helper to retrieve the ID of the default student."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM students WHERE name = 'Default Student'")
    row = cursor.fetchone()
    conn.close()
    if row:
        return row['id']
    return 1

def add_assessment(student_id: int, filename: str, overall_score: float, accuracy_percentage: float) -> int:
    """Record a new assessment attempt and return its ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO assessments (student_id, filename, overall_score, accuracy_percentage) VALUES (?, ?, ?, ?)",
        (student_id, filename, overall_score, accuracy_percentage)
    )
    assessment_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return assessment_id

def save_concept_score(assessment_id: int, concept_name: str, status: str, marks: float, confidence_score: float, student_answer: str, correct_answer: str, explanation: str):
    """Save an individual concept score entry for an assessment."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO concept_scores 
           (assessment_id, concept_name, status, marks, confidence_score, student_answer, correct_answer, explanation) 
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (assessment_id, concept_name, status, marks, confidence_score, student_answer, correct_answer, explanation)
    )
    conn.commit()
    conn.close()

def save_weak_topic(concept_name: str, weakness_score: float, confidence_score: float, details: Dict[str, Any]):
    """Insert or update a weak topic's analytical metadata and notes."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # We want to check if the topic is already marked as completed.
    # If the user is re-adding it due to a new poor performance, we reset its completed status.
    cursor.execute("SELECT is_completed FROM weak_topics WHERE concept_name = ?", (concept_name,))
    row = cursor.fetchone()
    is_completed = 0
    if row and row['is_completed'] == 1:
        # Reset if they perform poorly again
        is_completed = 0
        
    cursor.execute(
        """INSERT INTO weak_topics (
            concept_name, is_completed, last_studied, weakness_score, confidence_score,
            reason, common_mistakes, missing_prerequisites, important_keywords,
            important_formulas, real_world_examples, revision_checklist, estimated_study_time, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(concept_name) DO UPDATE SET
            is_completed = excluded.is_completed,
            weakness_score = excluded.weakness_score,
            confidence_score = excluded.confidence_score,
            reason = excluded.reason,
            common_mistakes = excluded.common_mistakes,
            missing_prerequisites = excluded.missing_prerequisites,
            important_keywords = excluded.important_keywords,
            important_formulas = excluded.important_formulas,
            real_world_examples = excluded.real_world_examples,
            revision_checklist = excluded.revision_checklist,
            estimated_study_time = excluded.estimated_study_time,
            notes = excluded.notes;""",
        (
            concept_name,
            is_completed,
            None,
            weakness_score,
            confidence_score,
            details.get("reason"),
            details.get("common_mistakes"),
            details.get("missing_prerequisites"),
            details.get("important_keywords"),
            details.get("important_formulas"),
            details.get("real_world_examples"),
            details.get("revision_checklist"),
            details.get("estimated_study_time"),
            details.get("notes")
        )
    )
    conn.commit()
    conn.close()

def mark_weak_topic_completed(concept_name: str):
    """Mark a weak topic as completed/studied by the student."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE weak_topics SET is_completed = 1, last_studied = ? WHERE concept_name = ?",
        (datetime.now().isoformat(), concept_name)
    )
    conn.commit()
    conn.close()

def get_all_weak_topics(include_completed: bool = False) -> List[Dict[str, Any]]:
    """Retrieve all recorded weak topics from the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    if include_completed:
        cursor.execute("SELECT * FROM weak_topics")
    else:
        cursor.execute("SELECT * FROM weak_topics WHERE is_completed = 0")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_weak_topic(concept_name: str) -> Optional[Dict[str, Any]]:
    """Retrieve details for a single weak topic."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM weak_topics WHERE concept_name = ?", (concept_name,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def delete_weak_topic(concept_name: str):
    """Remove a concept from weak topics (e.g. if student masters it)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM weak_topics WHERE concept_name = ?", (concept_name,))
    conn.commit()
    conn.close()

def get_learning_progress() -> List[Dict[str, Any]]:
    """Retrieve a chronological list of assessment scores to draw progress charts."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, filename, overall_score, accuracy_percentage, date_taken 
        FROM assessments 
        ORDER BY date_taken ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def write_progress_snapshot() -> None:
    """Export assessment history for dashboards or portable progress backups."""
    os.makedirs(DATABASE_FOLDER, exist_ok=True)
    with open(PROGRESS_FILE, "w", encoding="utf-8") as handle:
        json.dump(get_learning_progress(), handle, indent=2)

def get_latest_assessment() -> Optional[Dict[str, Any]]:
    """Retrieve the details of the most recent assessment attempt."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM assessments 
        ORDER BY date_taken DESC LIMIT 1
    """)
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    assessment = dict(row)
    
    cursor.execute("""
        SELECT * FROM concept_scores 
        WHERE assessment_id = ?
    """, (assessment['id'],))
    scores = cursor.fetchall()
    assessment['concept_scores'] = [dict(s) for s in scores]
    
    conn.close()
    return assessment
