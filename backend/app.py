import os       #interact with the operating system (e.g., get environment variables like API keys)
import json         #work with JSON data (data format for sending/receiving info)
import time         #work with time (e.g., pause execution, measure time)
import random       #generate random numbers (e.g., for random questions)
import datetime     #work with dates and times (e.g., record interview time)
from flask import Flask, render_template, request, redirect, session, jsonify
#Flask → main web framework to build the app
#render_template → load HTML pages
#request → get user input (form data)
#redirect → move user to another page
#session → store user login/session data
#jsonify → send data in JSON format (API response)

import sqlite3        #work with SQLite database (store user data, interviews)
from google import genai   #interact with Google Gemini AI (generate questions, analyze answers)
from dotenv import load_dotenv      #load environment variables from .env file

load_dotenv()

# Configure Gemini
api_keys = [k.strip() for k in os.getenv("GEMINI_API_KEY", "").split(",") if k.strip()]
current_key_index = 0

if api_keys:
    client = genai.Client(api_key=api_keys[current_key_index])
else:
    client = None
    print("WARNING: GEMINI_API_KEY not found in .env")

def rotate_api_key():
    """Switches the genai client to the next available API key."""
    global current_key_index, client
    if len(api_keys) > 1:
        current_key_index = (current_key_index + 1) % len(api_keys)
        # Re-initialize client with the next key
        client = genai.Client(api_key=api_keys[current_key_index])
        print(f"--- API LIMIT HIT: Rotated to Key #{current_key_index + 1} ---")
        return True
    return False

# Global question cache to avoid repeated file reads
QUESTIONS_CACHE = {}
try:
    q_path = os.path.join(os.path.dirname(__file__), 'questions.json')
    if os.path.exists(q_path):
        with open(q_path, 'r') as f:
            QUESTIONS_CACHE = json.load(f)
except Exception as e:
    print(f"Error loading questions.json: {e}")

base_dir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
template_dir = os.path.join(base_dir, 'frontend', 'templates')
static_dir = os.path.join(base_dir, 'frontend', 'static')

app = Flask(__name__, template_folder=template_dir, static_folder=static_dir, static_url_path='/frontend/static') 
app.secret_key = "secret123" #required for sessions (user login)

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

# --- Fallback Helper ---
def get_fallback_question(interview_type, role, history=[]):
    """Loads a random question from cached questions.json that hasn't been asked yet."""
    try:
        data = QUESTIONS_CACHE
        if not data:
            return "Can you tell me more about your recent experience?"
        
        asked_questions = [msg['text'].lower().strip() for msg in history if msg['role'] == 'bot']
        
        if interview_type == 'Technical':
            role_questions = data.get('Technical', {}).get(role, [])
            if not role_questions:
                # Fallback to Software Engineer if specific role not found
                role_questions = data.get('Technical', {}).get('Software Engineer', [])
            
            # Filter out already asked
            available = [q for q in role_questions if q['question'].lower().strip() not in asked_questions]
            if not available:
                return random.choice(role_questions)['question'] if role_questions else "Tell me about a project you worked on."
            return random.choice(available)['question']
        else:
            hr_questions = data.get('HR', [])
            available = [q for q in hr_questions if q['question'].lower().strip() not in asked_questions]
            if not available:
                return random.choice(hr_questions)['question'] if hr_questions else "What are your career goals?"
            return random.choice(available)['question']
    except Exception as e:
        print(f"Error loading fallback questions: {e}")
        return "Can you tell me more about your recent experience?"

# --- Gemini Retry Helper ---
def call_gemini_with_retry(prompt, model_id='gemini-2.0-flash', max_retries=3):    
    """Calls client.models.generate_content with fast exponential backoff and key rotation."""
    if not client:
        raise Exception("Gemini client not initialized.")

    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model=model_id,
                contents=prompt
            )
            return response
        except Exception as e:
            err_str = str(e)
            if '429' in err_str or 'ResourceExhausted' in err_str:
                if rotate_api_key():
                    continue 
                
                # Faster wait for real-time interaction
                wait = (1.5 ** attempt) + random.uniform(0.1, 0.5)
                print(f"Rate limit hit (attempt {attempt+1}/{max_retries}). Waiting {wait:.1f}s...")
                time.sleep(wait)
            else:
                raise  # Re-raise non-rate-limit errors immediately
    # If all retries exhausted, raise the last error
    raise Exception(f"Gemini API rate limit exceeded after {max_retries} retries.")

@app.route('/api/next_question', methods=['POST'])
def api_next_question():
    data = request.json
    role = data.get('role', 'Software Engineer')
    difficulty = data.get('difficulty', 'Medium')
    interview_type = data.get('type', 'Technical')  # 'Technical' or 'General'
    history = data.get('history', [])  # Array of {role: 'bot'/'user', text: '...'}

    if not api_keys:
        return jsonify({"question": "Error: GEMINI_API_KEY not set. Please set it in .env file."}), 500

    print(f"--- Generating next question [{interview_type} | {difficulty}] ---")

    # Phase calculation: one phase per exchange (question + answer = 1 exchange)
    num_exchanges = len(history) // 2

    if interview_type == 'Technical':
        phases = [
            ("Warm-Up", "Ask the candidate to briefly introduce themselves from a technical perspective, mention their tech stack, or describe a recent project."),
            ("Core Knowledge – Basics", "Ask a fundamental concept question relevant to the role (e.g., OOP, data structures, core language features)."),
            ("Core Knowledge – Concepts", "Ask about a deeper concept: polymorphism, inheritance, memory, or similar. Request an example."),
            ("Project-Based", "Ask the candidate to explain one of their projects: their role, a key challenge they faced, and how they solved it."),
            ("Problem-Solving", "Give a short coding or logic question appropriate to the difficulty level (e.g., reverse a string, find duplicates in an array)."),
            ("Scenario-Based", "Ask a real-world scenario: what would they do if code fails in production, or how they debug a difficult bug."),
            ("Advanced / Depth Check", "Ask a deeper technical question: memory management, compilation process, or system design — only if difficulty is Medium or Hard."),
            ("Closing", "Invite the candidate to ask any questions they have for the interviewer.")
        ]
    else:  # General / HR
        phases = [
            ("Introduction", "Ask the candidate to tell you about themselves and their background."),
            ("Personal Motivation", "Ask why they chose this field and what their career goals are."),
            ("Strengths & Weaknesses", "Ask about their key strengths and one area they are actively improving."),
            ("Behavioral – STAR", "Ask about a challenge they faced and how they handled it, or a time they worked in a team."),
            ("Situation-Based", "Ask how they would handle a difficult situation: team disagreement, failure, or working under pressure."),
            ("Fit & Motivation", "Ask why the interviewer should hire them or what makes them stand out."),
            ("Closing", "Ask where they see themselves in 5 years and invite them to ask any questions.")
        ]

    phase_idx = min(num_exchanges, len(phases) - 1)
    phase_name, phase_instruction = phases[phase_idx]

    # Difficulty-based question length control
    if difficulty == 'Easy':
        length_rule = "Keep your question very short — one sentence only. Friendly, simple, and conversational tone."
    elif difficulty == 'Hard':
        length_rule = "Your question can be detailed and probing. Include relevant context or constraints where needed."
    else:  # Medium
        length_rule = "Keep your question concise — 1 to 2 sentences. Clear and direct."

    # For General interviews, role is irrelevant — treat as generic candidate
    if interview_type == 'Technical':
        context_line = f"You are conducting a Technical interview for a '{role}' role. Difficulty: {difficulty}."
    else:
        context_line = f"You are conducting a General (HR) interview. Difficulty: {difficulty}. Do NOT ask technical or role-specific questions."

    prompt = f"{context_line}\n"
    prompt += f"Current Phase: {phase_name} — {phase_instruction}\n\n"
    prompt += "STRICT RULES:\n"
    prompt += f"- {length_rule}\n"
    prompt += "- Stay exactly within the current phase. Do not jump ahead.\n"
    prompt += "- NEVER repeat a question already present in the conversation history.\n"
    prompt += "- If the candidate gave a weak or incorrect answer, briefly acknowledge it critically before asking the next question.\n"
    prompt += "- Output ONLY the question text. No markdown, no labels, no preamble.\n\n"

    if history:
        prompt += "Conversation so far:\n"
        for msg in history:
            sender = "Interviewer" if msg['role'] == 'bot' else "Candidate"
            prompt += f"{sender}: {msg['text']}\n"
        prompt += "\n"

    prompt += f"Now generate exactly ONE question for the '{phase_name}' phase. Ensure it is NOT a duplicate."

    try:
        start_t = time.time()
        response = call_gemini_with_retry(prompt)
        duration = time.time() - start_t
        question = response.text.strip()
        
        # Advanced check against history to prevent repetition (even if phrasing varies)
        bot_history = [msg['text'].lower().strip() for msg in history if msg['role'] == 'bot']
        
        is_repeat = False
        new_q_lower = question.lower().strip()
        new_q_words = set(new_q_lower.split())
        
        for old_q in bot_history:
            old_q_words = set(old_q.split())
            if not old_q_words: continue
            
            # Check for high word overlap (Jaccard similarity style)
            intersection = new_q_words.intersection(old_q_words)
            overlap_ratio = len(intersection) / len(old_q_words)
            
            if overlap_ratio > 0.6: # If 60% of words match, it's likely a repeat
                is_repeat = True
                break
        
        if is_repeat:
            print(f"--- DEBUG: AI repeated a question pattern. Triggering fallback. ---")
            question = get_fallback_question(interview_type, role, history)
            
        print(f"--- DEBUG: Question generated in {duration:.1f}s: {question} ---")
        return jsonify({"question": question})
    except Exception as e:
        print(f"--- FAILURE in api_next_question: {e} ---")
        question = get_fallback_question(interview_type, role, history)
        print(f"DEBUG: Using fallback question: {question}")
        return jsonify({"question": question})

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
    
    role = request.form.get('role', '')
    interview_type = request.form.get('interview_type', 'Technical')
    duration = request.form.get('duration', '00:00')
    transcript_json = request.form.get('transcript', '[]')
    
    try:
        transcript = json.loads(transcript_json)
    except:
        transcript = []

    # Default scores inside fallback
    confidence = 0.0
    correctness = 0.0
    strategy = 0.0
    score = 0.0
    feedback = "No answer provided or captured. Please ensure your microphone is working and you participate in the interview."

    # Pre-check for unanswered questions
    user_msgs = [m['text'] for m in transcript if m['role'] == 'user']
    actual_content = [m for m in user_msgs if "(No audible response recorded)" not in m and len(m.strip()) > 5]
    
    if not transcript or not actual_content:
        # If no real answer was given, keep scores at 0
        print("--- DEBUG: No actual content found in transcript. Score 0. ---")
    elif api_keys:
        try:
            print(f"--- Starting Evaluation [{interview_type}] ---")
            start_eval_t = time.time()
            eval_context = f"for a '{role}' Technical role" if (interview_type == 'Technical' and role) else "for a General (HR) interview"
            prompt = f"You are a mock interview evaluator. Critically analyze this transcript {eval_context}:\n\n"
            for msg in transcript:
                sender = "Interviewer" if msg['role'] == 'bot' else "Candidate"
                prompt += f"{sender}: {msg['text']}\n"

            prompt += """\n\nEvaluate the interview and return a strict JSON response.
Do NOT be overly positive. If the candidate's answers were generic, short, or had poor depth, reflect that in the score.
Provide 3-4 professional and HIGHLY SPECIFIC sentences referencing their actual words and gaps.

JSON Structure (raw JSON only, no markdown):
{
  "correctness": <0-100, accuracy and depth of answers>,
  "confidence": <0-100, delivery, clarity, and conciseness>,
  "strategy": <0-100, structure, pacing, and use of examples>,
  "feedback_text": "<Specific, honest feedback citing actual answers and areas to improve>"
}"""

            # Use faster retry for evaluation too
            response = call_gemini_with_retry(prompt, max_retries=3)
            eval_duration = time.time() - start_eval_t
            output_text = response.text.replace("```json", "").replace("```", "").strip()

            print(f"DEBUG: Evaluation generated in {eval_duration:.1f}s.")

            evaluation = json.loads(output_text)
            correctness = float(evaluation.get('correctness', 0))
            confidence = float(evaluation.get('confidence', 0))
            strategy = float(evaluation.get('strategy', 0))
            feedback = evaluation.get('feedback_text', feedback)
            score = round((confidence + correctness + strategy) / 3, 2)

        except Exception as e:
            print(f"Error during AI evaluation: {e}")
            # --- Keyword-based Evaluation Fallback ---
            matched_keywords = []
            all_keywords = []
            try:
                data = QUESTIONS_CACHE
                flat_transcript = " ".join([m.lower() for m in actual_content]).strip()
                
                if not flat_transcript or len(flat_transcript) < 10:
                    feedback = "It seems we couldn't capture much of your response. Please ensure your microphone is working and you speak clearly."
                    correctness, confidence, strategy, score = 0, 0, 0, 0
                else:
                    if interview_type == 'Technical':
                        role_key = next((k for k in data.get('Technical', {}).keys() if k.lower() == role.lower()), 'Software Engineer')
                        role_qs = data.get('Technical', {}).get(role_key, [])
                        for q_obj in role_qs:
                            all_keywords.extend([k.lower() for k in q_obj.get('keywords', [])])
                    else:
                        hr_qs = data.get('HR', [])
                        for q_obj in hr_qs:
                            all_keywords.extend([k.lower() for k in q_obj.get('keywords', [])])
                    
                    all_keywords = list(set(all_keywords))
                    for kw in all_keywords:
                        if kw in flat_transcript:
                            matched_keywords.append(kw)
                    
                    match_count = len(matched_keywords)
                    # Stricter scoring for fallback
                    correctness = min(90.0, (match_count / 10) * 100) 
                    if match_count == 0: correctness = 0.0
                    
                    # Ignore the length of placeholder text
                    confidence = min(85.0, (len(flat_transcript) / 1000) * 100)
                    strategy = 50.0 if match_count > 3 else 0.0
                    
                    score = round((confidence + correctness + strategy) / 3, 2)
                    
                    if score > 0:
                        kw_str = ", ".join(matched_keywords[:6])
                        feedback = f"AI Analysis (Local Fallback): You mentioned topics like '{kw_str}'. To improve, provide more detailed examples."
                    else:
                        feedback = "AI Analysis (Local Fallback): Your answers lacked the specific keywords for this role. Try to use more technical terminology."
            except Exception as final_e:
                print(f"Critical Fallback Failure: {final_e}")
                feedback = f"Evaluation failed due to connectivity issues. Please try again later."
    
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