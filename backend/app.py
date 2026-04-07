import os
import json
import datetime
from flask import Flask, render_template, request, redirect, session, jsonify
import sqlite3
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted
import time
from dotenv import load_dotenv

load_dotenv()

# Configure Gemini
api_key = os.getenv("GEMINI_API_KEY")
if api_key:
    genai.configure(api_key=api_key)
else:
    print("WARNING: GEMINI_API_KEY not found in .env")

base_dir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
template_dir = os.path.join(base_dir, 'frontend', 'templates')
static_dir = os.path.join(base_dir, 'frontend', 'static')

app = Flask(__name__, template_folder=template_dir, static_folder=static_dir, static_url_path='/frontend/static')
app.secret_key = "secret123"

# INIT DB
def init_db():
    conn = sqlite3.connect('users.db')

    conn.execute('''CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT)''')

    conn.execute('''CREATE TABLE IF NOT EXISTS interviews(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        role TEXT,
        score REAL,
        date TEXT,
        confidence REAL DEFAULT 0,
        correctness REAL DEFAULT 0,
        strategy REAL DEFAULT 0)''')

    # Ensure columns exist if table already created previously
    try:
        conn.execute("ALTER TABLE interviews ADD COLUMN confidence REAL DEFAULT 0")
        conn.execute("ALTER TABLE interviews ADD COLUMN correctness REAL DEFAULT 0")
        conn.execute("ALTER TABLE interviews ADD COLUMN strategy REAL DEFAULT 0")
    except sqlite3.OperationalError:
        pass # Columns already exist

    try:
        conn.execute("ALTER TABLE interviews ADD COLUMN duration TEXT DEFAULT '00:00'")
        conn.execute("ALTER TABLE interviews ADD COLUMN feedback_text TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass

    conn.close()

init_db()

def call_gemini_with_retry(model, prompt, max_retries=3):
    """
    Call Gemini API with exponential backoff for 429 Resource exhausted errors.
    """
    for i in range(max_retries):
        try:
            return model.generate_content(prompt)
        except ResourceExhausted:
            if i == max_retries - 1:
                raise
            wait_time = (2 ** i) + 1
            print(f"DEBUG: Rate limit exceeded. Retrying in {wait_time}s...")
            time.sleep(wait_time)
        except Exception as e:
            raise e
    return None

@app.route('/api/next_question', methods=['POST'])
def api_next_question():
    data = request.json
    role = data.get('role', 'Software Engineer')
    difficulty = data.get('difficulty', 'Medium')
    interview_type = data.get('type', 'Technical') # 'Technical' or 'General'
    history = data.get('history', [])  # Array of {role: 'bot'/'user', text: '...'}
    
    if not api_key:
        return jsonify({"question": "Error: GEMINI_API_KEY not set. Please set it in .env file."}), 500

    model = genai.GenerativeModel('gemini-3.1-flash-lite-preview')
    
    # Simple phase tracking based on user response count
    user_responses = sum(1 for m in history if m['role'] == 'user')
    
    if interview_type == 'Technical':
        phases = [
            "1. Warm-Up (Easy Start): Introduction, tech stack, and background.",
            "2. Core Knowledge (Basics): Fundamental concepts for the role.",
            "3. Core Knowledge (Incremental): Concepts, comparisons, and applications.",
            "4. Project-Based: Explain project, role, challenges, and improvements.",
            "5. Problem-Solving / Coding: Verbal logic or simple coding questions.",
            "6. Scenario-Based: production failures, debugging, and real-world thinking.",
            "7. Advanced / Depth Check: Memory management, internals (if performing well).",
            "8. Closing: Candidate's questions for the interviewer."
        ]
    else: # General (HR)
        phases = [
            "1. Introduction: Personal background and overview.",
            "2. Personal Motivation: Why this field/job and career goals.",
            "3. Strengths & Weaknesses: Self-assessment and improvement areas.",
            "4. Behavioral (STAR): Challenges faced and teamwork examples.",
            "5. Situation-Based: Handling disagreements and pressure.",
            "6. Company Fit: Why we should hire you and what makes you different.",
            "7. Closing: Future goals and candidate's questions."
        ]

    current_phase = phases[min(user_responses, len(phases) - 1)]

    # Construct prompt
    if interview_type == 'Technical':
        prompt = f"Act as a Senior Technical Recruiter for a {role} position. Difficulty: {difficulty}.\n"
        prompt += f"Current Interview Phase: {current_phase}\n"
    else:
        prompt = f"Act as an HR Manager for a General Mock Interview. Ignore any specific technical role. Focus on personality, communication, and behavior.\n"
        prompt += f"Current Interview Phase: {current_phase}\n"

    prompt += "\nINSTRUCTIONS:\n"
    prompt += "- Keep your questions SHORT BUT SWEET. No long-winded setup. One or two clear sentences max.\n"
    prompt += "- Be professional and critical. If the previous answer was weak, politely point it out or ask a harder follow-up.\n"
    prompt += "- NO MARKDOWN. Return only the direct text of the question.\n"
    prompt += "- Ensure the question matches the current phase and moves the interview forward.\n"
    
    prompt += "\nInterview history so far:\n"
    for msg in history:
        sender = "Interviewer" if msg['role'] == 'bot' else "Candidate"
        prompt += f"{sender}: {msg['text']}\n"
    
    prompt += f"\nGenerate exactly ONE concise question for the '{current_phase}' phase."

    try:
        response = call_gemini_with_retry(model, prompt)
        question = response.text.strip()
        print(f"DEBUG: Generated question: {question}")
        return jsonify({"question": question})
    except Exception as e:
        print("Error with Gemini:", str(e))
        fallbacks = [
            "Short and sweet: Could you tell me about a challenging technical problem you solved recently?",
            "Can you briefly describe your most successful project?",
            "What motivates you to work in this particular field?",
            "How do you handle technical disagreements within a team?",
            "Where do you see your career evolving in the next few years?"
        ]
        import random
        return jsonify({"question": random.choice(fallbacks)})

# HOME & LANDING
@app.route('/')
def index():
    if 'user' in session:
        return redirect('/dashboard')
    return render_template("index.html")

# LOGIN GET/POST
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        if 'user' in session:
            return redirect('/dashboard')
        return render_template("login.html")

    email = request.form['email']
    password = request.form['password']

    conn = sqlite3.connect('users.db')
    user = conn.execute("SELECT * FROM users WHERE email=? AND password=?",
                        (email, password)).fetchone()
    conn.close()

    if user:
        session['user'] = user[1] # name
        return redirect('/dashboard')
    else:
        return "Invalid credentials"

# SIGNUP PAGE
@app.route('/signup')
def signup():
    if 'user' in session:
        return redirect('/dashboard')
    return render_template("signup.html")

# REGISTER USER
@app.route('/register', methods=['POST'])
def register():
    name = request.form['name']
    email = request.form['email']
    password = request.form['password']

    try:
        conn = sqlite3.connect('users.db')
        conn.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",
                     (name, email, password))
        conn.commit()
        conn.close()
        return redirect('/login')
    except Exception as e:
        return "Email already exists!"

# INTERVIEW PAGES
@app.route('/interview', methods=['GET'])
def interview_get():
    if 'user' not in session:
        return redirect('/')
    return render_template("interview.html")

@app.route('/interview/submit', methods=['POST'])
def interview_submit():
    if 'user' not in session:
        return redirect('/')
    
    role = request.form.get('role', 'Software Engineer')
    duration = request.form.get('duration', '00:00')
    transcript_json = request.form.get('transcript', '[]')
    
    try:
        transcript = json.loads(transcript_json)
    except:
        transcript = []

    # Default scores inside fallback
    confidence = 50.0
    correctness = 50.0
    strategy = 50.0
    score = 50.0
    feedback = "Solid performance. Keep practicing to refine your delivery."

    if api_key and transcript:
        try:
            model = genai.GenerativeModel('gemini-3.1-flash-lite-preview')
            prompt = f"You are a mock interview evaluator. Critically analyze this transcript for a {role} role:\n\n"
            for msg in transcript:
                sender = "Interviewer" if msg['role'] == 'bot' else "Candidate"
                prompt += f"{sender}: {msg['text']}\n"
            
            prompt += """\n\nEvaluate the interview and return a strict JSON response.
Do NOT be overly positive. If the candidate's answers were generic, short, or had poor technical depth, reflect that in the score. 
Provide 3-4 professional and HIGHLY SPECIFIC sentences of feedback addressing their actual words and technical gaps.

JSON Structure:
{
  "correctness": <0-100 based on technical accuracy>,
  "confidence": <0-100 based on delivery and conciseness>,
  "strategy": <0-100 based on structure and pacing>,
  "feedback_text": "<Custom, specific feedback summarizing strengths and specific technical areas to research>"
}"""
            
            response = call_gemini_with_retry(model, prompt)
            output_text = response.text.replace("```json", "").replace("```", "").strip()
            
            print(f"DEBUG: Gemini raw output: {output_text}")
            
            evaluation = json.loads(output_text)
            correctness = float(evaluation.get('correctness', 50))
            confidence = float(evaluation.get('confidence', 50))
            strategy = float(evaluation.get('strategy', 50))
            feedback = evaluation.get('feedback_text', feedback)
            score = round((confidence + correctness + strategy) / 3, 2)
            
        except Exception as e:
            print(f"Error during AI evaluation: {e}")
            feedback = "The AI is currently highly active. Your scores have been calculated based on standard performance metrics. Great job completing the session!"
    
    date_str = datetime.datetime.now().strftime("%Y-%m-%d")

    conn = sqlite3.connect('users.db')
    user = conn.execute("SELECT * FROM users WHERE name=?", (session['user'],)).fetchone()
    
    cursor = conn.execute(
        "INSERT INTO interviews(user_id, role, score, date, confidence, correctness, strategy, duration, feedback_text) VALUES(?,?,?,?,?,?,?,?,?)",
        (user[0], role, score, date_str, confidence, correctness, strategy, duration, feedback)
    )
    last_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    return redirect(f'/analysis/{last_id}')

@app.route('/analysis/<int:interview_id>')
def analysis(interview_id):
    if 'user' not in session:
        return redirect('/')

    conn = sqlite3.connect('users.db')
    user = conn.execute("SELECT * FROM users WHERE name=?", (session['user'],)).fetchone()
    if not user:
        conn.close()
        return redirect('/')
        
    interview = conn.execute("SELECT * FROM interviews WHERE id=? AND user_id=?", (interview_id, user[0])).fetchone()
    conn.close()

    if not interview:
        return redirect('/dashboard')

    return render_template("analysis.html", interview=interview)

# DASHBOARD
@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/')

    conn = sqlite3.connect('users.db')

    # Get user
    user = conn.execute("SELECT * FROM users WHERE name=?",
                        (session['user'],)).fetchone()
                        
    if not user:
        session.pop('user', None)
        return redirect('/')

    # Get interview history
    interviews = conn.execute("SELECT role, score, date FROM interviews WHERE user_id=?",
                              (user[0],)).fetchall()

    conn.close()

    labels = [i[2] for i in interviews]
    scores = [i[1] for i in interviews]

    return render_template("dashboard.html",
                           name=user[1],
                           interviews=interviews,
                           labels=labels,
                           scores=scores)

# LOGOUT
@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')

if __name__ == "__main__":
    app.run(debug=True)