from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
import mysql.connector
from mysql.connector import errorcode
import os
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField
from wtforms.validators import DataRequired, Email, Length

load_dotenv()

app = Flask(__name__, static_folder='static', template_folder='templates')
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-this')

# DB config desde .env
DB_NAME = os.getenv('DB_NAME', 'Proyectobiblioteca')
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = int(os.getenv('DB_PORT', '3306'))

db_config = {
    'user': DB_USER,
    'password': DB_PASSWORD,
    'host': DB_HOST,
    'port': DB_PORT,
    'database': DB_NAME,
    'autocommit': True
}

# Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'  # redirige a login si no autenticado

# Clases y formularios
class User(UserMixin):
    def __init__(self, id_, nombre, email, password_hash, rol):
        self.id = id_
        self.nombre = nombre
        self.email = email
        self.password_hash = password_hash
        self.rol = rol

    def is_admin(self):
        return self.rol == 'admin'

class LoginForm(FlaskForm):
    email = StringField('email', validators=[DataRequired(), Email(), Length(max=200)])
    password = PasswordField('password', validators=[DataRequired(), Length(min=6)])

class RegisterForm(FlaskForm):
    nombre = StringField('nombre', validators=[DataRequired(), Length(max=150)])
    email = StringField('email', validators=[DataRequired(), Email(), Length(max=200)])
    password = PasswordField('password', validators=[DataRequired(), Length(min=6)])

# DB helpers
def get_db_connection(use_db=True):
    cfg = db_config.copy()
    if not use_db:
        cfg = cfg.copy()
        cfg.pop('database', None)
    return mysql.connector.connect(**cfg)

def init_db():
    """Crea DB y tablas necesarias (libro y usuario) y un admin inicial si no existe."""
    try:
        # Crear base de datos si no existe
        conn = get_db_connection(use_db=False)
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` DEFAULT CHARACTER SET 'utf8mb4'")
        cursor.close()
        conn.close()

        # Asegurar tabla libro
        conn = get_db_connection()
        cursor = conn.cursor()
        create_table_libro = """
        CREATE TABLE IF NOT EXISTS libro (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titulo VARCHAR(255) NOT NULL,
            autor VARCHAR(255),
            isbn VARCHAR(100) UNIQUE,
            editorial VARCHAR(255),
            ejemplares INT DEFAULT 1,
            genero VARCHAR(100),
            sinopsis TEXT,
            creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
        cursor.execute(create_table_libro)

        # Asegurar tabla usuario
        create_table_usuario = """
        CREATE TABLE IF NOT EXISTS usuario (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nombre VARCHAR(150) NOT NULL,
            email VARCHAR(200) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            rol ENUM('admin','user') DEFAULT 'user',
            creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
        cursor.execute(create_table_usuario)
        cursor.close()
        conn.close()

        # Crear admin inicial si no existe (desde .env)
        admin_email = os.getenv('ADMIN_EMAIL', 'admin@biblioteca.local')
        admin_password = os.getenv('ADMIN_PASSWORD', 'admin123')
        admin_name = os.getenv('ADMIN_NAME', 'Admin')

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM usuario WHERE email = %s", (admin_email,))
        if cursor.fetchone() is None:
            pwd_hash = generate_password_hash(admin_password)
            cursor.execute("INSERT INTO usuario (nombre, email, password_hash, rol) VALUES (%s,%s,%s,%s)",
                           (admin_name, admin_email, pwd_hash, 'admin'))
            conn.commit()
            print("Admin inicial creado:", admin_email)
        cursor.close()
        conn.close()

        print("Base de datos y tablas inicializadas.")
    except Exception as e:
        print("Error init_db:", e)

# Flask-Login loader
@login_manager.user_loader
def load_user(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, email, password_hash, rol FROM usuario WHERE id = %s", (user_id,))
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        if row:
            return User(id_=row[0], nombre=row[1], email=row[2], password_hash=row[3], rol=row[4])
    except:
        pass
    return None

from functools import wraps

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            return jsonify({'ok': False, 'msg': 'Solo administradores pueden realizar esta acción.'}), 403
        return f(*args, **kwargs)
    return decorated_function


# Rutas de autenticación
@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not (nombre and email and password):
            return jsonify({'ok': False, 'msg': 'Todos los campos son obligatorios.'}), 400

        pwd_hash = generate_password_hash(password)
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("INSERT INTO usuario (nombre, email, password_hash, rol) VALUES (%s,%s,%s,%s)",
                           (nombre, email, pwd_hash, 'user'))
            conn.commit()
            cursor.close()
            conn.close()
            return jsonify({'ok': True, 'msg': 'Registro exitoso. Ya puedes iniciar sesión.'})
        except mysql.connector.IntegrityError:
            return jsonify({'ok': False, 'msg': 'El correo ya está registrado.'}), 400
        except Exception as e:
            return jsonify({'ok': False, 'msg': str(e)}), 500
    return render_template('register.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT id, nombre, email, password_hash, rol FROM usuario WHERE email = %s", (email,))
            row = cursor.fetchone()
            cursor.close()
            conn.close()
            if row and check_password_hash(row[3], password):
                user_obj = User(id_=row[0], nombre=row[1], email=row[2], password_hash=row[3], rol=row[4])
                login_user(user_obj)
                return jsonify({'ok': True, 'msg': 'Inicio de sesión correcto.'})
            else:
                return jsonify({'ok': False, 'msg': 'Correo o contraseña incorrectos.'}), 401
        except Exception as e:
            return jsonify({'ok': False, 'msg': str(e)}), 500
    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

# Rutas de la app (libros)
@app.route('/')
def index():
    # pasar info del usuario para mostrar en navbar
    return render_template('index.html', user=current_user if current_user.is_authenticated else None)

@app.route('/libros-page')
@login_required 
def libros_page():
        return render_template('libros.html', user=current_user)

@app.route('/libros', methods=['GET'])
def mostrar_libros():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT titulo, autor, isbn, editorial, ejemplares, genero, sinopsis FROM libro ORDER BY creado_en DESC")
        rows = cursor.fetchall()
        libros_list = []
        for r in rows:
            libros_list.append({
                'titulo': r[0],
                'autor': r[1],
                'isbn': r[2],
                'editorial': r[3],
                'ejemplares': r[4],
                'genero': r[5],
                'sinopsis': r[6]
            })
        cursor.close()
        conn.close()
        return jsonify({'libros': libros_list})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/registrar_libro', methods=['POST'])
@admin_required
def registrar_libro():
    data = request.form or request.json
    titulo = data.get('titulo')
    autor = data.get('autor')
    isbn = data.get('isbn')
    editorial = data.get('editorial')
    ejemplares = data.get('ejemplares') or 1
    genero = data.get('genero')
    sinopsis = data.get('sinopsis')

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        query = "INSERT INTO libro (titulo, autor, isbn, editorial, ejemplares, genero, sinopsis) VALUES (%s,%s,%s,%s,%s,%s,%s)"
        cursor.execute(query, (titulo, autor, isbn, editorial, ejemplares, genero, sinopsis))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({'ok': True, 'msg': 'Libro registrado exitosamente.'})
    except mysql.connector.IntegrityError:
        return jsonify({'ok': False, 'msg': 'ISBN ya existe.'}), 400
    except Exception as e:
        return jsonify({'ok': False, 'msg': str(e)}), 500


@app.route('/editar_libro', methods=['POST'])
@login_required
def editar_libro():
    if not current_user.is_admin():
        return jsonify({'ok': False, 'msg': 'No autorizado'}), 403

    data = request.get_json()
    isbn_original = data.get('isbn_original')

    if not isbn_original:
        return jsonify({'ok': False, 'msg': 'ISBN original no recibido'}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Obtener datos actuales del libro
        cursor.execute("SELECT * FROM libro WHERE isbn = %s", (isbn_original,))
        libro_actual = cursor.fetchone()
        if not libro_actual:
            cursor.close()
            conn.close()
            return jsonify({'ok': False, 'msg': 'Libro no encontrado'})

        # Reemplazar solo campos no vacíos
        campos = ['titulo', 'autor', 'isbn', 'editorial', 'ejemplares', 'genero', 'sinopsis']
        valores = []
        for campo in campos:
            nuevo_valor = data.get(campo)
            if nuevo_valor is None or str(nuevo_valor).strip() == '':
                valores.append(libro_actual[campo])  # mantener el actual
            else:
                valores.append(nuevo_valor)

        # Ejecutar actualización
        sql = """
            UPDATE libro 
            SET titulo=%s, autor=%s, isbn=%s, editorial=%s, ejemplares=%s, genero=%s, sinopsis=%s
            WHERE isbn=%s
        """
        valores.append(isbn_original)
        cursor.execute(sql, valores)
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({'ok': True, 'msg': 'Libro actualizado correctamente'})
    except Exception as e:
        print('Error al editar libro:', e)
        return jsonify({'ok': False, 'msg': 'Error al editar el libro'})


@app.route('/eliminar_libro', methods=['POST'])
@admin_required
def eliminar_libro():
    data = request.form or request.json
    isbn_a_eliminar = data.get('isbn')
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        query = "DELETE FROM libro WHERE isbn = %s"
        cursor.execute(query, (isbn_a_eliminar,))
        conn.commit()
        affected = cursor.rowcount
        cursor.close()
        conn.close()
        if affected == 0:
            return jsonify({'ok': False, 'msg': 'Libro no encontrado.'}), 404
        return jsonify({'ok': True, 'msg': 'Libro eliminado correctamente.'})
    except Exception as e:
        return jsonify({'ok': False, 'msg': str(e)}), 500
    
# GESTIÓN DE PRÉSTAMOS
@app.route('/prestar_libro', methods=['POST'])
@login_required
def prestar_libro():
    """Permite a un usuario solicitar un préstamo de un libro."""
    data = request.get_json()
    isbn = data.get('isbn')

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # obtener libro id
        cursor.execute("SELECT id FROM libro WHERE isbn=%s", (isbn,))
        libro = cursor.fetchone()
        if not libro:
            return jsonify({'ok': False, 'msg': 'Libro no encontrado.'}), 404

        libro_id = libro[0]

        # verificar si ya tiene un préstamo activo del mismo libro
        cursor.execute("""
            SELECT id FROM prestamo
            WHERE usuario_id=%s AND libro_id=%s AND devuelto=FALSE
        """, (current_user.id, libro_id))
        if cursor.fetchone():
            return jsonify({'ok': False, 'msg': 'Ya tienes un préstamo activo de este libro.'}), 400

        cursor.execute("INSERT INTO prestamo (usuario_id, libro_id) VALUES (%s, %s)", (current_user.id, libro_id))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({'ok': True, 'msg': 'Préstamo solicitado exitosamente.'})
    except Exception as e:
        return jsonify({'ok': False, 'msg': str(e)}), 500


@app.route('/prestamos')
@admin_required
def ver_prestamos():
    """Vista para administradores: lista todos los préstamos."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT p.id, u.nombre AS usuario, l.titulo AS libro, p.fecha_prestamo,
                   p.fecha_devolucion, p.devuelto
            FROM prestamo p
            JOIN usuario u ON p.usuario_id = u.id
            JOIN libro l ON p.libro_id = l.id
            ORDER BY p.fecha_prestamo DESC
        """)
        prestamos = cursor.fetchall()
        cursor.close()
        conn.close()
        return render_template('prestamos.html', prestamos=prestamos)
    except Exception as e:
        return jsonify({'ok': False, 'msg': str(e)}), 500


@app.route('/devolver_libro', methods=['POST'])
@admin_required
def devolver_libro():
    data = request.get_json()
    prestamo_id = data.get('id')

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE prestamo
            SET devuelto=TRUE, fecha_devolucion=NOW()
            WHERE id=%s
        """, (prestamo_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({'ok': True, 'msg': 'Libro marcado como devuelto.'})
    except Exception as e:
        return jsonify({'ok': False, 'msg': str(e)}), 500

# Ejecutar app
if __name__ == '__main__':
    init_db()
    app.run(debug=True)
