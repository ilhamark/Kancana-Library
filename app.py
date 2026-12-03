import os
import secrets
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, Response, abort, flash, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=3 * 1024 * 1024, SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32))
database = Path(os.getenv("KANCANA_DB", Path(app.instance_path) / "library.sqlite3"))
jakarta = ZoneInfo("Asia/Jakarta")

schema = """
CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL,
    category TEXT NOT NULL, copies INTEGER NOT NULL CHECK(copies > 0),
    fee INTEGER NOT NULL CHECK(fee >= 0), art TEXT DEFAULT '📚',
    color INTEGER DEFAULT 0, cover BLOB, mime TEXT
);
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS loans (
    id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL REFERENCES books(id),
    member_id INTEGER NOT NULL REFERENCES members(id), started TEXT NOT NULL,
    due TEXT NOT NULL, returned TEXT, fee INTEGER NOT NULL CHECK(fee >= 0),
    paid_on TEXT
);
CREATE INDEX IF NOT EXISTS active_book_loans ON loans(book_id) WHERE returned IS NULL;
"""

demo_books = [
    ("Pesta di Hutan", "Nara Pramesti", "Cerita Bergambar", 4, 5000, "🦊", 0),
    ("Laut Punya Cerita", "Dinda Larasati", "Pengetahuan", 3, 6000, "🐋", 1),
    ("Ke Mana Bulan Pergi?", "Maya Anggraini", "Dongeng", 2, 5000, "🌙", 2),
    ("Petualangan Biji Kecil", "Raka Andini", "Pengetahuan", 4, 4500, "🌱", 3),
    ("Sore Bersama Nenek", "Laras Maheswari", "Cerita Bergambar", 3, 5000, "🪁", 4),
    ("Kereta ke Awan", "Bima Arya", "Dongeng", 2, 5500, "🚂", 5),
]

def connect():
    db = sqlite3.connect(database)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def today():
    return datetime.now(jakarta).date()


def initialize():
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.executescript(schema)
        if os.getenv("KANCANA_DEMO") == "1":
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM books LIMIT 1").fetchone():
                db.executemany(
                    "INSERT INTO books(title, author, category, copies, fee, art, color) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    demo_books,
                )


initialize()


@app.before_request
def protect_forms():
    if request.method == "POST" and (
        not session.get("csrf")
        or not secrets.compare_digest(request.form.get("csrf", "").encode(), session["csrf"].encode())
    ):
        abort(400, "Formulir kedaluwarsa. Muat ulang halaman.")


@app.context_processor
def template_helpers():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(24)
    return {"csrf": session["csrf"], "today": today().isoformat()}


@app.template_filter("rupiah")
def rupiah(value):
    return "Rp" + f"{value:,}".replace(",", ".")


@app.template_filter("tanggal")
def tanggal(value):
    return date.fromisoformat(value).strftime("%d/%m/%Y")


def catalog(db):
    return db.execute("""
        SELECT id, title, author, category, copies, fee, art, color, cover IS NOT NULL AS cover, copies - (
            SELECT COUNT(*) FROM loans WHERE book_id = books.id AND returned IS NULL
        ) AS available FROM books ORDER BY id
    """).fetchall()


@app.get("/")
def index():
    section = request.args.get("tab", "koleksi")
    if section not in ("koleksi", "transaksi", "anggota", "pendapatan"):
        abort(404)
    day = today()
    month = request.args.get("bulan", day.isoformat()[:7])
    try:
        month_start = date.fromisoformat(month + "-01")
    except ValueError:
        month_start = day.replace(day=1)
    month = month_start.isoformat()[:7]
    with closing(connect()) as db:
        books = catalog(db)
        members = db.execute("SELECT * FROM members ORDER BY name, id").fetchall()
        loans = [dict(loan) for loan in db.execute("""
            SELECT loans.*, books.title, members.name FROM loans
            JOIN books ON books.id = book_id JOIN members ON members.id = member_id
            ORDER BY loans.id DESC
        """)]
    for loan in loans:
        loan["duration"] = ((date.fromisoformat(loan["returned"]) if loan["returned"] else day)
                            - date.fromisoformat(loan["started"])).days
        loan["late"] = not loan["returned"] and loan["due"] < day.isoformat()
    receipts = [loan for loan in loans if (loan["paid_on"] or "")[:7] == month]
    query = request.args.get("q", "").strip()
    search = query.casefold()
    category = request.args.get("kategori", "")
    view = "list" if request.args.get("view") == "list" else "grid"
    shown = [b for b in books if (not category or category == b["category"])
             and search in f'{b["title"]} {b["author"]} {b["category"]}'.casefold()]
    return render_template(
        "index.html", section=section, books=books, shown=shown, members=members, loans=loans,
        receipts=receipts, revenue=sum(loan["fee"] for loan in receipts), month=month,
        active=sum(not loan["returned"] for loan in loans), late=sum(loan["late"] for loan in loans),
        due_default=(day + timedelta(days=7)).isoformat(), view=view, query=query, category=category,
        categories=sorted({book["category"] for book in books}),
        monthly_revenue=sum(l["fee"] for l in loans if (l["paid_on"] or "")[:7] == day.isoformat()[:7]),
    )


def required(name, limit=120):
    value = request.form.get(name, "").strip()
    if not value or len(value) > limit:
        raise ValueError("Lengkapi kolom wajib sesuai batas karakter.")
    return value


def amount(name, minimum=0, maximum=1_000_000_000):
    value = int(request.form.get(name, ""))
    if not minimum <= value <= maximum:
        raise ValueError("Angka yang dimasukkan di luar batas.")
    return value


def cover_data():
    file = request.files.get("cover")
    if not file or not file.filename:
        return None, None
    raw = file.read()
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return raw, "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return raw, "image/jpeg"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return raw, "image/webp"
    raise ValueError("Sampul harus berupa PNG, JPG, atau WebP.")


@app.post("/buku")
def save_book():
    try:
        fields = (required("title"), required("author"), required("category", 60),
                  amount("copies", 1, 10000), amount("fee"))
        cover, mime = cover_data()
        book_id = request.form.get("book")
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if book_id:
                borrowed = db.execute(
                    "SELECT COUNT(*) FROM loans WHERE book_id = ? AND returned IS NULL", (book_id,)
                ).fetchone()[0]
                if fields[3] < borrowed:
                    raise ValueError("Jumlah eksemplar tidak boleh kurang dari jumlah yang sedang dipinjam.")
                changed = db.execute("""UPDATE books SET title=?, author=?, category=?, copies=?, fee=?,
                    cover=COALESCE(?, cover), mime=COALESCE(?, mime) WHERE id=?""", (*fields, cover, mime, book_id))
                if not changed.rowcount:
                    raise ValueError("Buku tidak ditemukan.")
            else:
                db.execute("""INSERT INTO books(title, author, category, copies, fee, cover, mime, color)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (*fields, cover, mime, secrets.randbelow(6)))
        flash("Buku berhasil disimpan.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("index", tab="koleksi"), code=303)


@app.get("/sampul/<int:book_id>")
def cover(book_id):
    with closing(connect()) as db:
        book = db.execute("SELECT cover, mime FROM books WHERE id = ?", (book_id,)).fetchone()
    if not book or not book["cover"]:
        abort(404)
    return Response(book["cover"], mimetype=book["mime"], headers={"X-Content-Type-Options": "nosniff"})


@app.post("/anggota")
def add_member():
    try:
        contact = request.form.get("contact", "").strip()
        if len(contact) > 100:
            raise ValueError("Kontak terlalu panjang.")
        with closing(connect()) as db, db:
            db.execute("INSERT INTO members(name, contact) VALUES (?, ?)", (required("name"), contact))
        flash("Anggota berhasil ditambahkan.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("index", tab="anggota"), code=303)


@app.post("/peminjaman")
def add_loan():
    try:
        day = today()
        due = date.fromisoformat(request.form.get("due", ""))
        if due < day:
            raise ValueError("Jatuh tempo harus hari ini atau sesudahnya.")
        book_id = amount("book", 1)
        member_id = amount("member", 1)
        fee = amount("fee")
        paid_on = day.isoformat() if request.form.get("paid") == "1" else None
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            book = next((book for book in catalog(db) if book["id"] == book_id), None)
            if not book or book["available"] < 1:
                raise ValueError("Eksemplar buku ini sedang tidak tersedia.")
            if not db.execute("SELECT 1 FROM members WHERE id = ?", (member_id,)).fetchone():
                raise ValueError("Anggota tidak ditemukan.")
            db.execute("""INSERT INTO loans(book_id, member_id, started, due, fee, paid_on)
                VALUES (?, ?, ?, ?, ?, ?)""", (book_id, member_id, day.isoformat(), due.isoformat(), fee, paid_on))
        flash("Peminjaman berhasil dicatat.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("index", tab="transaksi"), code=303)


@app.post("/transaksi/<int:loan_id>/<action>")
def update_loan(loan_id, action):
    if action == "kembalikan":
        sql = "UPDATE loans SET returned = ? WHERE id = ? AND returned IS NULL"
        message = "Pengembalian berhasil dicatat."
    elif action == "bayar":
        sql = "UPDATE loans SET paid_on = ? WHERE id = ? AND paid_on IS NULL"
        message = "Pembayaran berhasil dicatat."
    else:
        abort(404)
    with closing(connect()) as db, db:
        changed = db.execute(sql, (today().isoformat(), loan_id)).rowcount
    flash(message if changed else "Status transaksi sudah diproses atau transaksi tidak ditemukan.",
          "success" if changed else "error")
    return redirect(url_for("index", tab="transaksi"), code=303)


@app.errorhandler(413)
def too_large(_error):
    flash("Ukuran sampul maksimal 3 MB, termasuk data formulir.", "error")
    return redirect(url_for("index"), code=303)


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "3000")))
