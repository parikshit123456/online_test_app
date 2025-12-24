from flask import Flask, render_template, request, redirect, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from db_config import get_db_connection

import os
from flask import Flask

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "fallback-secret")

# ---------------- USER LOGIN ----------------
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        db = get_db_connection()
        cursor = db.cursor()   # ✅ PyMySQL correct

        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        cursor.close()
        db.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            return redirect('/dashboard')

        flash("Invalid email or password")

    return render_template('login.html')


# ---------------- REGISTER ----------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')

        hashed_password = generate_password_hash(password)

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                (name, email, hashed_password)
            )
            db.commit()
            flash("Registration successful. Please login.")
        except Exception as e:
            db.rollback()
            flash("Email already exists or database error")
            print("Register Error:", e)
        finally:
            cursor.close()
            db.close()

        return redirect('/')

    return render_template('register.html')


# ---------------- DASHBOARD ----------------
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/')
    return render_template('dashboard.html')


# ---------------- TEST ----------------
@app.route('/test', methods=['GET', 'POST'])
def test():
    if 'user_id' not in session:
        return redirect('/')

    # 🚫 Prevent page refresh
    if request.method == 'GET':
        if session.get('exam_started'):
            # Refresh detected → logout user
            session.clear()
            return redirect('/')
        else:
            session['exam_started'] = True

    db = get_db_connection()
    cursor = db.cursor()

    cursor.execute("SELECT * FROM questions")
    questions = cursor.fetchall()

    if request.method == 'POST':
        score = 0
        detailed_results = []

        for q in questions:
            user_answer = request.form.get(str(q['id']))
            correct_answer = str(q['correct_option'])

            is_correct = user_answer == correct_answer
            if is_correct:
                score += 1

            detailed_results.append({
                'question': q['question'],
                'options': [
                    q['option1'],
                    q['option2'],
                    q['option3'],
                    q['option4']
                ],
                'user_answer': user_answer,
                'correct_answer': correct_answer,
                'is_correct': is_correct
            })

        cursor.execute(
            "INSERT INTO results (user_id, score) VALUES (%s, %s)",
            (session['user_id'], score)
        )
        db.commit()

        session.pop('exam_started', None)  # ✅ clear flag
        session['score'] = score
        session['detailed_results'] = detailed_results

        cursor.close()
        db.close()

        return redirect('/result')

    cursor.close()
    db.close()
    return render_template('test.html', questions=questions)


# ---------------- RESULT ----------------
@app.route('/result')
def result():
    if 'user_id' not in session:
        return redirect('/')

    return render_template(
        'result.html',
        score=session.get('score', 0),
        details=session.get('detailed_results', [])
    )


# ---------------- ADMIN LOGIN ----------------
@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT * FROM admin WHERE username=%s AND password=%s",
            (username, password)
        )
        admin = cursor.fetchone()

        cursor.close()
        db.close()

        if admin:
            session['admin'] = True
            return redirect('/admin/dashboard')

        flash("Invalid admin credentials")

    return render_template('admin/admin_login.html')

# ---------------- ADMIN DASHBOARD ----------------
import math
import csv
from flask import Response

@app.route('/admin/dashboard')
def admin_dashboard():
    if 'admin' not in session:
        return redirect('/admin')

    # ---- Query params ----
    search_email = request.args.get('email', '')
    search_name = request.args.get('name', '')
    page = int(request.args.get('page', 1))
    limit = 5
    offset = (page - 1) * limit

    db = get_db_connection()
    cursor = db.cursor()

    # ---- Total questions (NEW) ----
    cursor.execute("SELECT COUNT(*) AS total FROM questions")
    total_questions = cursor.fetchone()['total']

    # ---- Count total result rows ----
    count_query = """
        SELECT COUNT(*) AS total
        FROM results
        JOIN users ON results.user_id = users.id
        WHERE users.email LIKE %s AND users.name LIKE %s
    """
    cursor.execute(count_query, (f"%{search_email}%", f"%{search_name}%"))
    total = cursor.fetchone()['total']
    total_pages = math.ceil(total / limit)

    # ---- Fetch paginated results ----
    cursor.execute("""
        SELECT users.name, users.email, results.score, results.created_at
        FROM results
        JOIN users ON results.user_id = users.id
        WHERE users.email LIKE %s AND users.name LIKE %s
        ORDER BY results.score DESC
        LIMIT %s OFFSET %s
    """, (f"%{search_email}%", f"%{search_name}%", limit, offset))

    results = cursor.fetchall()

    # ---- Top scorers ----
    cursor.execute("""
        SELECT users.name, MAX(results.score) AS max_score
        FROM results
        JOIN users ON results.user_id = users.id
        GROUP BY users.id
        ORDER BY max_score DESC
        LIMIT 5
    """)
    top_scorers = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template(
        "admin/admin_dashboard.html",
        results=results,
        top_scorers=top_scorers,
        total_questions=total_questions,   # ✅ NEW
        page=page,
        total_pages=total_pages,
        search_email=search_email,
        search_name=search_name
    )

@app.route('/admin/export')
def export_results():
    if 'admin' not in session:
        return redirect('/admin')

    db = get_db_connection()
    cursor = db.cursor()

    cursor.execute("""
        SELECT users.name, users.email, results.score, results.created_at
        FROM results
        JOIN users ON results.user_id = users.id
        ORDER BY results.created_at DESC
    """)

    rows = cursor.fetchall()
    cursor.close()
    db.close()

    def generate():
        yield "Name,Email,Score,Date\n"
        for r in rows:
            yield f"{r['name']},{r['email']},{r['score']},{r['created_at']}\n"

    return Response(
        generate(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=results.csv"}
    )

# ---------------- MANAGE QUESTIONS ----------------
@app.route('/admin/questions', methods=['GET', 'POST'])
def manage_questions():
    if 'admin' not in session:
        return redirect('/admin')

    db = get_db_connection()
    cursor = db.cursor()

    if request.method == 'POST':
        cursor.execute("""
            INSERT INTO questions
            (question, option1, option2, option3, option4, correct_option)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            request.form.get('question'),
            request.form.get('o1'),
            request.form.get('o2'),
            request.form.get('o3'),
            request.form.get('o4'),
            request.form.get('correct')
        ))
        db.commit()

    cursor.execute("SELECT * FROM questions ORDER BY id DESC")
    questions = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template('admin/manage_questions.html', questions=questions)

# ---------------- DELETE QUESTION ----------------
@app.route('/admin/question/delete/<int:id>')
def delete_question(id):
    if 'admin' not in session:
        return redirect('/admin')

    db = get_db_connection()
    cursor = db.cursor()

    cursor.execute("DELETE FROM questions WHERE id=%s", (id,))
    db.commit()

    cursor.close()
    db.close()

    return redirect('/admin/questions')


# ---------------- EDIT QUESTION ----------------
@app.route('/admin/question/edit/<int:id>', methods=['GET', 'POST'])
def edit_question(id):
    if 'admin' not in session:
        return redirect('/admin')

    db = get_db_connection()
    cursor = db.cursor()

    if request.method == 'POST':
        cursor.execute("""
            UPDATE questions
            SET question=%s, option1=%s, option2=%s, option3=%s,
                option4=%s, correct_option=%s
            WHERE id=%s
        """, (
            request.form.get('question'),
            request.form.get('o1'),
            request.form.get('o2'),
            request.form.get('o3'),
            request.form.get('o4'),
            request.form.get('correct'),
            id
        ))
        db.commit()

        cursor.close()
        db.close()
        return redirect('/admin/questions')

    cursor.execute("SELECT * FROM questions WHERE id=%s", (id,))
    question = cursor.fetchone()

    cursor.close()
    db.close()

    return render_template('admin/edit_question.html', q=question)

# ---------------- RESULT HISTORY ----------------
@app.route('/history')
def history():
    if 'user_id' not in session:
        return redirect('/')

    db = get_db_connection()
    cursor = db.cursor()

    # Fetch user results
    cursor.execute(
        "SELECT score, created_at FROM results WHERE user_id=%s ORDER BY created_at DESC",
        (session['user_id'],)
    )
    results = cursor.fetchall()

    # Fetch total questions
    cursor.execute("SELECT COUNT(*) AS total FROM questions")
    total_questions = cursor.fetchone()['total']

    cursor.close()
    db.close()

    return render_template(
        'history.html',
        results=results,
        total_questions=total_questions
    )

# ---------------- LOGOUT ----------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run()


