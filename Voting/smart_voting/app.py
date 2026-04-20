from flask import Flask, render_template, request, redirect, session, url_for, flash
from werkzeug.utils import secure_filename
import os, sqlite3, random, base64
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

app = Flask(__name__)
app.secret_key = "supersecretkey"

UPLOAD_FOLDER = 'static/uploads'
KNOWN_FOLDER  = 'known_faces'

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(KNOWN_FOLDER,  exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


# ------------------- DB SETUP -------------------
def init_db():
    conn = sqlite3.connect('voters.db')
    cur  = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT,
            age        INTEGER,
            gender     TEXT,
            email      TEXT,
            aadhaar    TEXT,
            voter_id   TEXT,
            address    TEXT,
            image_path TEXT,
            has_voted  INTEGER DEFAULT 0
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS parties (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            party_name TEXT,
            votes      INTEGER DEFAULT 0
        )
    ''')

    conn.commit()
    conn.close()

init_db()


# ------------------- SEND OTP -------------------
def send_otp(email):
    otp = str(random.randint(100000, 999999))
    session['otp'] = otp

    print("=" * 40)
    print(f"  EMAIL : {email}")
    print(f"  OTP   : {otp}")
    print("=" * 40)

    # ---------- Gmail credentials ----------
    SENDER_EMAIL    = "danielamalraj309@gmail.com"
    SENDER_PASSWORD = "yqzccghtuezdmzlj"       # Gmail App Password
    # ---------------------------------------

    # Build a proper MIME email
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Smart Voting System – Your OTP"
    msg["From"]    = SENDER_EMAIL
    msg["To"]      = email

    plain_text = (
        f"Dear Voter,\n\n"
        f"Your One-Time Password (OTP) for Smart Voting login is:\n\n"
        f"    {otp}\n\n"
        f"This OTP is valid for this session only.\n"
        f"Do NOT share it with anyone.\n\n"
        f"Regards,\n"
        f"Smart Voting System"
    )

    html_text = f"""
    <html>
      <body style="font-family:Arial,sans-serif;background:#f4f4f4;padding:30px;">
        <div style="max-width:480px;margin:auto;background:#fff;border-radius:10px;
                    padding:30px;box-shadow:0 2px 8px rgba(0,0,0,0.1);">
          <h2 style="color:#2c3e50;">Smart Voting System</h2>
          <p>Dear Voter,</p>
          <p>Your One-Time Password (OTP) for login is:</p>
          <div style="font-size:36px;font-weight:bold;letter-spacing:10px;
                      color:#27ae60;text-align:center;margin:20px 0;">
            {otp}
          </div>
          <p>This OTP is valid for this session only.<br>
             <strong>Do NOT share it with anyone.</strong></p>
          <hr style="border:none;border-top:1px solid #eee;margin:20px 0;">
          <p style="color:#888;font-size:12px;">Smart Voting System – Secure Electronic Voting</p>
        </div>
      </body>
    </html>
    """

    msg.attach(MIMEText(plain_text, "plain"))
    msg.attach(MIMEText(html_text,  "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, email, msg.as_string())
        print(f"  OTP mail sent successfully to: {email}")
    except Exception as e:
        print(f"  MAIL FAILED: {e}")

    return True


import face_recognition_utils

# ---------------- FACE VERIFY ----------------
def verify_face(uploaded_img_path, name):
    filename = secure_filename(name + ".jpg")
    known_img_path = os.path.join(KNOWN_FOLDER, filename)
    
    if not os.path.exists(known_img_path):
        print(f"Known image not found for {name}")
        return False
        
    return face_recognition_utils.recognize_face(known_img_path, uploaded_img_path)


# ---------------- HOME ----------------
@app.route('/')
def home():
    return render_template('home.html')


# ---------------- REGISTER ----------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name     = request.form['name']
        age      = int(request.form['age'])

        if age < 18:
            return "Underage. Voting not allowed."

        gender   = request.form['gender']
        email    = request.form['email']
        aadhaar  = request.form['aadhaar']
        voter_id = request.form['voter_id']
        address  = request.form['address']

        file     = request.files['image']
        filename = secure_filename(name + ".jpg")
        filepath = os.path.join(KNOWN_FOLDER, filename)
        file.save(filepath)

        conn = sqlite3.connect('voters.db')
        conn.execute(
            '''INSERT INTO users (name, age, gender, email, aadhaar, voter_id, address, image_path)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            (name, age, gender, email, aadhaar, voter_id, address, filepath)
        )
        conn.commit()
        conn.close()

        flash("Registered Successfully", "success")
        return redirect(url_for('login'))

    return render_template('register.html')


# ---------------- LOGIN ----------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        name = request.form['name']
        session['voter_name'] = name

        img_data  = request.form['live_image_data'].split(',')[1]
        img_bytes = base64.b64decode(img_data)
        filepath  = os.path.join(UPLOAD_FOLDER, "live.jpg")

        with open(filepath, 'wb') as f:
            f.write(img_bytes)

        if verify_face(filepath, name):
            conn = sqlite3.connect('voters.db')
            cur  = conn.cursor()
            cur.execute("SELECT email FROM users WHERE name=?", (name,))
            user = cur.fetchone()
            conn.close()

            if user:
                email = user[0]
                session['email'] = email
                send_otp(email)
                flash(f"OTP sent to {email}", "success")
                return redirect(url_for('otp_verification'))

            return "User not found in database."

        return "Face Not Recognized."

    return render_template('login.html')


# ---------------- OTP VERIFY ----------------
@app.route('/otp_verification', methods=['GET', 'POST'])
def otp_verification():
    if request.method == 'POST':
        entered_otp = request.form['otp']

        if entered_otp == session.get('otp'):
            return redirect(url_for('vote'))
        else:
            flash("Invalid OTP. Please try again.", "danger")

    return render_template('otp_verification.html')


# ---------------- VOTE ----------------
@app.route('/vote', methods=['GET', 'POST'])
def vote():
    name = session.get('voter_name')

    conn = sqlite3.connect('voters.db')
    cur  = conn.cursor()

    cur.execute("SELECT has_voted FROM users WHERE name=?", (name,))
    user = cur.fetchone()

    if user and user[0] == 1:
        conn.close()
        return render_template('already_voted.html', voter_name=name)

    if request.method == 'POST':
        selected_party = request.form['party']

        cur.execute("UPDATE parties SET votes = votes + 1 WHERE party_name = ?", (selected_party,))
        cur.execute("UPDATE users SET has_voted = 1 WHERE name=?", (name,))

        conn.commit()
        conn.close()
        session.pop('otp', None)

        return render_template('vote_success.html',
                               voter_name=name,
                               party=selected_party)

    cur.execute("SELECT party_name FROM parties")
    parties = cur.fetchall()
    conn.close()

    return render_template('vote.html', parties=parties)


# ---------------- ADMIN LOGIN ----------------
@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username == "admin" and password == "admin":
            return redirect(url_for('admin_dashboard'))
        else:
            flash("Invalid Admin Login", "danger")

    return render_template('admin_login.html')


# ---------------- ADMIN DASHBOARD ----------------
@app.route('/admin/dashboard', methods=['GET', 'POST'])
def admin_dashboard():
    if request.method == 'POST':
        party_name = request.form['party']

        conn = sqlite3.connect('voters.db')
        conn.execute("INSERT INTO parties (party_name) VALUES (?)", (party_name,))
        conn.commit()
        conn.close()

    conn    = sqlite3.connect('voters.db')
    parties = conn.execute("SELECT party_name, votes FROM parties").fetchall()
    conn.close()

    return render_template('admin_dashboard.html', parties=parties)

# ---------------- DELETE PARTY ----------------
@app.route('/delete_party/<party_name>', methods=['POST'])
def delete_party(party_name):
    conn = sqlite3.connect('voters.db')
    conn.execute("DELETE FROM parties WHERE party_name = ?", (party_name,))
    conn.commit()
    conn.close()
    flash(f"{party_name} removed from ballot", "warning")
    return redirect(url_for('admin_dashboard'))


if __name__ == "__main__":
    app.run(debug=True)