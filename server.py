# server.py
import os
import sys  # <<< ÚJ IMPORT
import uuid
import psycopg2
from flask import Flask, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from flask_bcrypt import Bcrypt
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required, JWTManager

# ... (a kód többi része, a konfiguráció és a végpontok változatlanok maradnak) ...
# ... (a teljesség kedvéért az egész fájlt bemásolom, a változás a végén van) ...

# --- KONFIGURÁCIÓ ---
DB_NAME = "sajatadatbazis"
DB_USER = "mart"
DB_PASS = "martinka101A?"
DB_HOST = "localhost"
DB_PORT = "5432"

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

app = Flask(__name__)
app.config["JWT_SECRET_KEY"] = "test2131231232131231231231231232"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

bcrypt = Bcrypt(app)
jwt = JWTManager(app)

app.config["JWT_TOKEN_LOCATION"] = ["headers"]
app.config["JWT_HEADER_NAME"] = "Authorization"
app.config["JWT_HEADER_TYPE"] = "Bearer"

# --- ADATBÁZIS SEGÉDFÜGGVÉNYEK ---

def get_db_connection():
    """Létrehoz és visszaad egy új adatbázis-kapcsolatot."""
    conn = psycopg2.connect(
        dbname=DB_NAME, user=DB_USER, password=DB_PASS, host=DB_HOST, port=DB_PORT
    )
    return conn

def init_db():
    """Létrehozza (vagy törli és újra létrehozza) az adatbázis-sémát."""
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    
    conn = get_db_connection()
    cur = conn.cursor()
    # FIGYELEM: Ez a parancs törli az összes adatot!
    cur.execute("DROP TABLE IF EXISTS invitations, messages, room_members, rooms, users CASCADE;")
    cur.execute("""
        CREATE TABLE users (id SERIAL PRIMARY KEY, username VARCHAR(50) UNIQUE NOT NULL, password_hash VARCHAR(255) NOT NULL);
        CREATE TABLE rooms (id SERIAL PRIMARY KEY, name VARCHAR(100) NOT NULL, creator_id INTEGER REFERENCES users(id), created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE room_members (user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, room_id INTEGER REFERENCES rooms(id) ON DELETE CASCADE, PRIMARY KEY (user_id, room_id));
        CREATE TABLE messages (
            id SERIAL PRIMARY KEY,
            room_id INTEGER REFERENCES rooms(id) ON DELETE CASCADE NOT NULL,
            sender_id INTEGER REFERENCES users(id) ON DELETE CASCADE NOT NULL,
            message_text TEXT,
            image_url VARCHAR(255),
            timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT text_or_image_check CHECK (message_text IS NOT NULL OR image_url IS NOT NULL)
        );
        CREATE TABLE invitations (
            id SERIAL PRIMARY KEY,
            room_id INTEGER REFERENCES rooms(id) ON DELETE CASCADE NOT NULL,
            inviter_id INTEGER REFERENCES users(id) ON DELETE CASCADE NOT NULL,
            invitee_id INTEGER REFERENCES users(id) ON DELETE CASCADE NOT NULL,
            status VARCHAR(20) DEFAULT 'pending', -- lehet 'pending', 'accepted', 'declined'
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (room_id, invitee_id)
        );
    """)
    conn.commit()
    cur.close()
    conn.close()
    print(">>> Adatbázis-séma sikeresen inicializálva (minden adat törölve). <<<")


def allowed_file(filename):
    """Ellenőrzi, hogy a fájl kiterjesztése megengedett-e."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- API VÉGPONTOK (VÁLTOZATLANOK) ---
# ... (ide jön az összes @app.route-tal jelölt függvény, ahogy eddig is volt) ...
# ... (ezt a részt most nem másolom be újra, mert nem változik) ...
@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username, password = data.get('username'), data.get('password')
    if not username or not password: return jsonify({"msg": "Felhasználónév és jelszó megadása kötelező"}), 400
    hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s)", (username, hashed_password))
        conn.commit()
    except psycopg2.IntegrityError: return jsonify({"msg": "A felhasználónév már foglalt"}), 409
    finally: cur.close(); conn.close()
    return jsonify({"msg": "Sikeres regisztráció"}), 201

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username, password = data.get('username'), data.get('password')
    if not username or not password: return jsonify({"msg": "Felhasználónév és jelszó megadása kötelező"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, username, password_hash FROM users WHERE username = %s", (username,))
    user = cur.fetchone()
    cur.close(); conn.close()
    if user and bcrypt.check_password_hash(user[2], password):
        access_token = create_access_token(identity=str(user[0]))
        return jsonify(access_token=access_token, username=user[1])
    return jsonify({"msg": "Hibás felhasználónév vagy jelszó"}), 401

@app.route('/rooms', methods=['GET'])
@jwt_required()
def get_user_rooms():
    current_user_id = get_jwt_identity()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT r.id, r.name FROM rooms r JOIN room_members rm ON r.id = rm.room_id WHERE rm.user_id = %s ORDER BY r.name", (current_user_id,))
    rooms = [{"id": row[0], "name": row[1]} for row in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify(rooms)

@app.route('/rooms/create', methods=['POST'])
@jwt_required()
def create_room():
    current_user_id = get_jwt_identity()
    data = request.get_json()
    if not data or not data.get('name') or not data.get('name').strip(): return jsonify({"msg": "A szoba neve nem lehet üres"}), 422
    room_name = data.get('name').strip()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO rooms (name, creator_id) VALUES (%s, %s) RETURNING id", (room_name, current_user_id))
    new_room_id = cur.fetchone()[0]
    cur.execute("INSERT INTO room_members (user_id, room_id) VALUES (%s, %s)", (current_user_id, new_room_id))
    conn.commit()
    cur.close(); conn.close()
    return jsonify({"id": new_room_id, "name": room_name}), 201
    
@app.route('/rooms/<int:room_id>/invite', methods=['POST'])
@jwt_required()
def invite_to_room(room_id):
    current_user_id = int(get_jwt_identity())
    username_to_invite = request.get_json().get('username')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM room_members WHERE user_id = %s AND room_id = %s", (current_user_id, room_id))
        if not cur.fetchone(): return jsonify({"msg": "Nincs jogosultságod meghívni ebbe a szobába"}), 403
        cur.execute("SELECT id FROM users WHERE username = %s", (username_to_invite,))
        user_to_invite_row = cur.fetchone()
        if not user_to_invite_row: return jsonify({"msg": "A megadott felhasználó nem létezik"}), 404
        user_to_invite_id = user_to_invite_row[0]
        if user_to_invite_id == current_user_id: return jsonify({"msg": "Magadat nem hívhatod meg."}), 400
        cur.execute("SELECT 1 FROM room_members WHERE user_id = %s AND room_id = %s", (user_to_invite_id, room_id))
        if cur.fetchone(): return jsonify({"msg": "Ez a felhasználó már tagja a szobának."}), 409
        cur.execute("INSERT INTO invitations (room_id, inviter_id, invitee_id) VALUES (%s, %s, %s)", (room_id, current_user_id, user_to_invite_id))
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        return jsonify({"msg": "Ennek a felhasználónak már van egy függőben lévő meghívója ebbe a szobába."}), 409
    finally: cur.close(); conn.close()
    return jsonify({"msg": f"Meghívó sikeresen elküldve '{username_to_invite}' felhasználónak."})

@app.route('/invitations', methods=['GET'])
@jwt_required()
def get_my_invitations():
    current_user_id = get_jwt_identity()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT i.id, r.name, u.username 
        FROM invitations i
        JOIN rooms r ON i.room_id = r.id
        JOIN users u ON i.inviter_id = u.id
        WHERE i.invitee_id = %s AND i.status = 'pending'
    """, (current_user_id,))
    invites = [{"id": row[0], "room_name": row[1], "inviter": row[2]} for row in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify(invites)

@app.route('/invitations/<int:invitation_id>/accept', methods=['POST'])
@jwt_required()
def accept_invitation(invitation_id):
    current_user_id = int(get_jwt_identity())
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT room_id, invitee_id FROM invitations WHERE id = %s AND status = 'pending'", (invitation_id,))
        invite = cur.fetchone()
        if not invite or invite[1] != current_user_id: return jsonify({"msg": "Érvénytelen vagy nem neked szóló meghívó."}), 404
        room_id, user_id = invite
        cur.execute("INSERT INTO room_members (user_id, room_id) VALUES (%s, %s)", (user_id, room_id))
        cur.execute("UPDATE invitations SET status = 'accepted' WHERE id = %s", (invitation_id,))
        conn.commit()
    except psycopg2.Error as e:
        conn.rollback()
        return jsonify({"msg": f"Adatbázis hiba: {e}"}), 500
    finally: cur.close(); conn.close()
    return jsonify({"msg": "Meghívó elfogadva."})

@app.route('/invitations/<int:invitation_id>/decline', methods=['POST'])
@jwt_required()
def decline_invitation(invitation_id):
    current_user_id = int(get_jwt_identity())
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE invitations SET status = 'declined' WHERE id = %s AND invitee_id = %s AND status = 'pending'", (invitation_id, current_user_id))
        if cur.rowcount == 0: return jsonify({"msg": "Érvénytelen vagy már feldolgozott meghívó."}), 404
        conn.commit()
    finally: cur.close(); conn.close()
    return jsonify({"msg": "Meghívó elutasítva."})

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=False)

@app.route('/rooms/<int:room_id>/messages', methods=['GET'])
@jwt_required()
def get_messages(room_id):
    current_user_id = get_jwt_identity()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM room_members WHERE user_id = %s AND room_id = %s", (current_user_id, room_id))
    if not cur.fetchone(): return jsonify({"msg": "Nincs jogosultságod ehhez a szobához"}), 403
    since_id = request.args.get('since_id', 0, type=int)
    cur.execute("SELECT m.id, u.username, m.message_text, m.timestamp, m.image_url FROM messages m JOIN users u ON m.sender_id = u.id WHERE m.room_id = %s AND m.id > %s ORDER BY m.id ASC", (room_id, since_id))
    messages = [{"id": row[0], "sender": row[1], "message": row[2], "timestamp": row[3].strftime("%H:%M"), "image_url": f"http://{request.host}{row[4]}" if row[4] else None} for row in cur.fetchall()]
    cur.close(); conn.close()
    return jsonify(messages)

@app.route('/rooms/<int:room_id>/send', methods=['POST'])
@jwt_required()
def send_message(room_id):
    current_user_id = get_jwt_identity()
    message_text = request.form.get('message')
    image_file = request.files.get('image')
    image_url_to_save = None

    if not message_text and not image_file: return jsonify({"msg": "Az üzenet nem lehet üres, és képet sem töltöttél fel"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM room_members WHERE user_id = %s AND room_id = %s", (current_user_id, room_id))
        if not cur.fetchone(): return jsonify({"msg": "Nincs jogosultságod ide írni"}), 403
        if image_file:
            if not allowed_file(image_file.filename): return jsonify({"msg": "Nem megengedett fájltípus."}), 400
            unique_filename = f"{uuid.uuid4()}.{image_file.filename.rsplit('.', 1)[1].lower()}"
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            image_file.save(save_path)
            image_url_to_save = f"/uploads/{unique_filename}"
        cur.execute("INSERT INTO messages (room_id, sender_id, message_text, image_url) VALUES (%s, %s, %s, %s)", (room_id, current_user_id, message_text, image_url_to_save))
        conn.commit()
    finally: cur.close(); conn.close()
    return jsonify({"status": "siker"}), 201
# --- <<< VÁLTOZÁS ITT KEZDŐDIK >>> ---

if __name__ == '__main__':
    # Ellenőrizzük, hogy a program kapott-e parancssori argumentumot
    # A sys.argv egy lista, ami a parancssori argumentumokat tartalmazza.
    # A sys.argv[0] mindig a script neve, a többi elem a felhasználó által megadott argumentum.
    if len(sys.argv) > 1 and sys.argv[1] == '--init-db':
        # Ha a felhasználó a '--init-db' kapcsolóval indította,
        # akkor lefuttatjuk az adatbázis-inicializáló függvényt.
        try:
            init_db()
        except psycopg2.Error as e:
            print(f"Hiba az adatbázis inicializálása közben: {e}")
            sys.exit(1) # Kilépés hibakóddal
    else:
        # Ha nem adta meg a kapcsolót, akkor csak elindítjuk a szervert.
        # Az init_db() itt NEM hívódik meg, így az adatok megmaradnak.
        print("Szerver indítása. Az adatbázis-inicializálás kihagyva.")
        print("Az adatbázis nullázásához indítsd a szervert a 'python server.py --init-db' paranccsal.")
        app.run(host='0.0.0.0', port=5000, debug=True)