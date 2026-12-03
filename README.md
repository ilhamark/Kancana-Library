# Kancana Library

Kancana Library adalah proyek aplikasi web untuk membantu petugas perpustakaan kecil mengelola koleksi buku, anggota, dan transaksi peminjaman.

## Cakupan awal

- **Katalog buku** — mencatat judul, penulis, dan jumlah eksemplar serta melihat ketersediaannya.
- **Anggota** — mendaftarkan anggota dan mencari data mereka saat mencatat transaksi.
- **Peminjaman** — mencatat buku yang dipinjam, nama anggota, dan tanggal jatuh tempo.
- **Pengembalian** — mencatat tanggal pengembalian dan memperbarui ketersediaan buku.

## Alur utama

Petugas memilih anggota dan buku yang tersedia, lalu mencatat tanggal jatuh tempo. Saat buku dikembalikan, petugas menutup transaksi sehingga eksemplar bisa dipinjam kembali.

## Status

Alpha tersedia untuk uji coba petugas.

### Menjalankan alpha

Jalankan perintah berikut menggunakan Python 3.11 atau lebih baru.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Buka http://127.0.0.1:3000. SQLite dibuat otomatis di `instance/library.sqlite3`. Untuk percobaan dengan enam buku fiktif, jalankan `KANCANA_DEMO=1 KANCANA_DB=instance/demo.sqlite3 .venv/bin/python app.py`.

Tarif dikenakan sekali per transaksi dan dapat disesuaikan saat peminjaman. Pendapatan dihitung berdasarkan tanggal pembayaran tercatat. Jatuh tempo awal adalah tujuh hari dan dapat diubah petugas. Tanggal mengikuti zona waktu Asia/Jakarta.

Alpha ditujukan untuk uji coba lokal atau pratinjau yang aksesnya dibatasi. Aplikasi belum punya login petugas. Gunakan data fiktif untuk uji coba.
