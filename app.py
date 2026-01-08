










from flask import Flask, render_template, request, jsonify, session
from rag_chatbot.chatbot_vector import answer_query, force_reload_for_site
from rag_chatbot.embed_store import build_vector_store
import subprocess, os, urllib.parse, glob, json, time, sys
from uuid import uuid4
import importlib
import rag_chatbot.chatbot_vector as cv
# from groq_manager import GroqManager

# Postgres imports
import psycopg2
from psycopg2.extras import RealDictCursor, Json

app = Flask(__name__)
app.secret_key = "super_secret_key"

# ===========================================================
# 🧠 Persistent Chat Memory (JSON backup)
# ==========================================================
CHAT_FILE = "saved_chats.json"
chat_sessions = {}

def load_chats_from_file():
    if os.path.exists(CHAT_FILE):
        try:
            with open(CHAT_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_chats_to_file(data):
    with open(CHAT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

# Load existing chats at startup
chat_sessions = load_chats_from_file()

# ==========================================================
# 🔢 Domain Name Management
# ==========================================================
def get_unique_domain_name(domain, exclude_session_id=None):
    """Generate unique domain name with suffix if needed"""
    existing_domains = []
    
    for sid, data in chat_sessions.items():
        if exclude_session_id and sid == exclude_session_id:
            continue
        locked_domain = data.get("locked_domain")
        if locked_domain:
            existing_domains.append(locked_domain)
    
    # Count occurrences of this domain
    base_count = existing_domains.count(domain)
    
    if base_count == 0:
        return domain
    
    # Check if domain already has suffix
    if '-' in domain:
        base_parts = domain.rsplit('-', 1)
        try:
            suffix = int(base_parts[1])
            base_domain = base_parts[0]
            # Count all variations of this base domain
            all_variations = [d for d in existing_domains if d.startswith(base_domain + '-')]
            return f"{base_domain}-{len(all_variations) + 1}"
        except ValueError:
            pass  # Not a numeric suffix, treat as base domain
    
    # Find all existing variations
    all_variations = [d for d in existing_domains if d == domain or d.startswith(domain + '-')]
    return f"{domain}-{len(all_variations) + 1}"

# ==========================================================
# 🔌 PostgreSQL Setup
# ==========================================================
PG_HOST = os.getenv("PG_HOST")
PG_DB   = os.getenv("PG_DB")
PG_USER = os.getenv("PG_USER")
PG_PASS = os.getenv("PG_PASS")
PG_PORT = os.getenv("PG_PORT")

def get_db_connection():
    return psycopg2.connect(
        host=PG_HOST,
        dbname=PG_DB,
        user=PG_USER,
        password=PG_PASS,
        port=PG_PORT
    )

# Try to open a persistent connection (used by helpers)
try:
    conn = get_db_connection()
    conn.autocommit = False
except Exception as e:
    print(f"⚠️ Could not connect to Postgres at startup: {e}")
    conn = None

def init_db_tables():
    """Create chat_sessions and chat_messages tables if they don't exist."""
    global conn
    if conn is None:
        try:
            conn = get_db_connection()
            conn.autocommit = False
        except Exception as e:
            print(f"⚠️ init_db_tables: cannot connect to DB: {e}")
            return

    create_sessions = """
    CREATE TABLE IF NOT EXISTS chat_sessions (
        id UUID PRIMARY KEY,
        created_at TIMESTAMP DEFAULT NOW(),
        locked_domain TEXT,
        last_updated TIMESTAMP DEFAULT NOW()
    );
    """
    create_messages = """
    CREATE TABLE IF NOT EXISTS chat_messages (
        id SERIAL PRIMARY KEY,
        session_id UUID REFERENCES chat_sessions(id) ON DELETE CASCADE,
        user_message TEXT,
        bot_message TEXT,
        created_at TIMESTAMP DEFAULT NOW()
    );
    """
    cur = conn.cursor()
    try:
        cur.execute(create_sessions)
        cur.execute(create_messages)
        conn.commit()
        cur.close()
        print("✅ Postgres tables ensured.")
    except Exception as e:
        conn.rollback()
        cur.close()
        print(f"⚠️ init_db_tables error: {e}")

# Initialize tables on startup
init_db_tables()

# ==========================================================
# 📌 Postgres Helper Functions
# ==========================================================
def db_create_session(session_id, locked_domain=None):
    """Insert session row if not exists. Safe to call multiple times."""
    global conn
    if conn is None:
        try:
            conn = get_db_connection()
            conn.autocommit = False
        except Exception as e:
            print(f"⚠️ db_create_session: cannot connect to DB: {e}")
            return

    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO chat_sessions (id, locked_domain)
            VALUES (%s, %s)
            ON CONFLICT (id) DO UPDATE SET locked_domain = COALESCE(chat_sessions.locked_domain, EXCLUDED.locked_domain)
        """, (session_id, locked_domain))
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"⚠️ db_create_session error: {e}")
    finally:
        cur.close()

def db_save_message(session_id, user_msg, bot_msg):
    """Save a single message pair and update session last_updated."""
    global conn
    if conn is None:
        try:
            conn = get_db_connection()
            conn.autocommit = False
        except Exception as e:
            print(f"⚠️ db_save_message: cannot connect to DB: {e}")
            return

    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO chat_messages (session_id, user_message, bot_message)
            VALUES (%s, %s, %s)
        """, (session_id, user_msg, bot_msg))
        cur.execute("""
            UPDATE chat_sessions
            SET last_updated = NOW()
            WHERE id = %s
        """, (session_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"⚠️ db_save_message error: {e}")
    finally:
        cur.close()

def db_delete_session(session_id):
    """Delete session and its messages from DB."""
    global conn
    if conn is None:
        try:
            conn = get_db_connection()
            conn.autocommit = False
        except Exception as e:
            print(f"⚠️ db_delete_session: cannot connect to DB: {e}")
            return

    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM chat_sessions WHERE id = %s", (session_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"⚠️ db_delete_session error: {e}")
    finally:
        cur.close()

# ==========================================================
# 🏠 Home Page
# ==========================================================
@app.route("/")
def home():
    return render_template("index.html")

# ==========================================================
# 🕷️ Crawl Endpoint
# ==========================================================

@app.route("/crawl", methods=["POST"])
def crawl_site():
    global chat_sessions
    try:
        data = request.get_json(force=True)
        url = data.get("url")
        max_pages = str(data.get("max_pages", 20))
        session_id = data.get("session_id")

        if not url or not url.strip():
            return jsonify({"status": "error", "error": "URL required."}), 400

        if not session_id:
            session_id = str(uuid4())

        chat = chat_sessions.get(session_id)
        if chat is None:
            chat_sessions[session_id] = {
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "messages": [],
                "locked_domain": None,
            }
            chat = chat_sessions[session_id]

        parsed = urllib.parse.urlparse(url)
        if not parsed.netloc:
            return jsonify({"status": "error", "error": "Invalid URL"}), 400

        domain = parsed.netloc.replace("www.", "")
        domain_fs = domain.replace(".", "_")

        locked = chat.get("locked_domain")
        if locked is None:
            # Generate unique domain name for sidebar display
            unique_domain = get_unique_domain_name(domain, exclude_session_id=session_id)
            chat["locked_domain"] = unique_domain
        elif locked != domain:
            # Extract base domain for comparison (remove suffix if exists)
            base_locked = locked.split('-')[0] if '-' in locked else locked
            if base_locked != domain:
                return jsonify({
                    "status": "error",
                    "error": f"This chat is locked to '{locked}'. Start new chat.",
                    "locked_domain": locked,
                    "session_id": session_id
                }), 400
            else:
                # Same base domain, use existing locked domain for display
                unique_domain = locked
        else:
            # Same domain, use existing locked domain for display
            unique_domain = locked

        save_chats_to_file(chat_sessions)
        print(f"🕷️ Crawling: {url}")

        python_executable = sys.executable
        result = subprocess.run(
            [python_executable, "crawl.py", "--start-url", url, "--limit", max_pages],
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="ignore"
        )

        if result.returncode != 0:
            error_msg = result.stderr or result.stdout or "Unknown error"
            return jsonify({"status": "error", "error": error_msg[-500:]}), 400

        # Pick latest JSON for this domain
        files = glob.glob(f"output/*{domain_fs}*.json")
        if not files:
            error_output = (result.stdout or result.stderr or "No output")[-500:]
            return jsonify({"status": "error", "error": error_output}), 400

        json_path = max(files, key=os.path.getmtime)
        print(f"📄 Using: {json_path}")

        added = build_vector_store(json_path, site_name=domain_fs)
        
        # 🔥 CRITICAL FIX: Force reload the collection cache
        print(f"🔄 Force reloading collection for {domain_fs}...")
        import gc
        gc.collect()  # Clear any lingering references
        cv.force_reload_for_site(domain_fs)
        print(f"✅ Collection reloaded and ready for queries")


        return jsonify({
            "status": "success",
            "domain": domain,  # Return actual domain for technical purposes
            "session_id": session_id,
            "json_file": json_path,
            "added_count": added,
            "locked_domain": unique_domain,  # Return display name for UI
            "crawl_log": (result.stdout or result.stderr)[-500:]
        })

    except Exception as e:
        print(f"❌ Crawl endpoint error: {e}")
        return jsonify({"status": "error", "error": str(e)}), 500

# ==========================================================
# 💬 Query Endpoint
# ==========================================================
@app.route("/query", methods=["POST"])
def query():
    global chat_sessions
    data = request.get_json()
    question = data.get("question")
    session_id = data.get("session_id")

    if not session_id:
        return jsonify({"answer": "Missing session ID."}), 400
    if not question:
        return jsonify({"answer": "Please type a question."}), 400
    if session_id not in chat_sessions:
        return jsonify({"answer": "Chat not found."}), 404

    # ALWAYS use locked_domain
    locked_domain = chat_sessions[session_id].get("locked_domain")
    if not locked_domain:
        return jsonify({"answer": "Please crawl a website first."}), 400

    # Extract base domain for site_name (remove suffix if exists)
    base_domain = locked_domain.split('-')[0] if '-' in locked_domain else locked_domain
    # Convert domain.com → domain_com
    site_name = base_domain.replace(".", "_")

    # Chat history
    history = chat_sessions[session_id]["messages"]
    history_context = "\n".join(
        [f"User: {m['user']}\nBot: {m['bot']}" for m in history[-5:]]
    )
    contextual_query = (
        f"Previous conversation:\n{history_context}\n\n"
        f"Current question: {question}"
    )

    # 🔄 Force reload embeddings for this domain
    import importlib
    import rag_chatbot.chatbot_vector as cv
    importlib.reload(cv)


    try:
        ans = answer_query(contextual_query, site_name=site_name)
    except Exception as e:
        ans = f"Internal error: {str(e)}"

    # Save conversation in JSON
    chat_sessions[session_id]["messages"].append({"user": question, "bot": ans})
    save_chats_to_file(chat_sessions)

    # Save in PostgreSQL
    try:
        db_save_message(session_id, question, ans)
    except Exception as e:
        print(f"⚠️ Warning: failed to save message to DB: {e}")

    return jsonify({"answer": ans, "session_id": session_id})

# ==========================================================
# Metadata / Session Management
# ==========================================================
@app.route("/get_chats")
def get_chats():
    return jsonify([
        {
            "id": sid,
            "created_at": data["created_at"],
            "count": len(data["messages"]),
            "site": data.get("locked_domain")  # <-- send domain if available
        }
        for sid, data in chat_sessions.items()
    ])


@app.route("/get_chat/<sid>")
def get_chat(sid):
    chat = chat_sessions.get(sid)
    if not chat:
        return jsonify({"error": "Chat not found"}), 404
    return jsonify(chat)

@app.route("/new_chat", methods=["POST"])
def new_chat():
    global chat_sessions
    new_id = str(uuid4())
    chat_sessions[new_id] = {
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "messages": []
    }
    # Save JSON backup
    save_chats_to_file(chat_sessions)
    # Create DB session row
    try:
        db_create_session(new_id)
    except Exception as e:
        print(f"⚠️ Warning: failed to create DB session: {e}")

    session["session_id"] = new_id
    return jsonify({"session_id": new_id})

@app.route("/delete_chat/<sid>", methods=["DELETE"])
def delete_chat(sid):
    global chat_sessions
    if sid in chat_sessions:
        chat_sessions.pop(sid)
        save_chats_to_file(chat_sessions)
        # Remove from DB too
        try:
            db_delete_session(sid)
        except Exception as e:
            print(f"⚠️ Warning: failed to delete DB session: {e}")

        if session.get("session_id") == sid:
            session.pop("session_id", None)
        return jsonify({"status": "deleted"})
    return jsonify({"error": "Chat not found"}), 404

@app.route("/reset_session", methods=["POST"])
def reset_session():
    if "session_id" in session:
        sid = session["session_id"]
        chat_sessions.pop(sid, None)
        session.pop("session_id", None)
        save_chats_to_file(chat_sessions)
        # Remove DB session
        try:
            db_delete_session(sid)
        except Exception as e:
            print(f"⚠️ Warning: failed to delete DB session: {e}")
    return jsonify({"status":"session reset"})

# ==========================================================
# Run App
# ==========================================================
if __name__ == "__main__":
    chat_sessions = load_chats_from_file()
    # Ensure DB tables exist (best-effort)
    try:
        init_db_tables()
    except Exception as e:
        print(f"⚠️ Warning: init_db_tables failed at runtime: {e}")
    app.run(debug=True, host="0.0.0.0", port=5000)
