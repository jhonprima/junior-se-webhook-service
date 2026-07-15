**How to run (One-line command):**
`pip install -r requirements.txt && uvicorn main:app`


# Engineering Decisions: Webhook Delivery Service

## 1. Delivery Semantics
**Keputusan:** *At-least-once delivery*.
**Alasan:** Sistem menjamin data pasti tidak akan hilang jika target mati, namun ada kemungkinan terkirim dua kali (misal: endpoint pelanggan berhasil memproses data, namun *timeout* saat mengirim respons *success* ke server kita, sehingga sistem kita menganggapnya gagal dan melakukan *retry*). Hal ini paling rasional karena mengimplementasikan *Exactly-once* sangat membebani komputasi. *Trade-off*: Pelanggan harus memastikan endpoint mereka *idempotent* (mampu menangani data duplikat).

## 2. Retry Behavior
**Keputusan:** Maksimal 5 kali percobaan menggunakan *Exponential Backoff*.
**Alasan:** Waktu tunggu antar-kegagalan akan semakin lama (2 detik, 4 detik, 8 detik, dst). Jika setelah 5 kali percobaan (*terminal state*) endpoint tidak merespons, status akan diubah menjadi `failed` dan sistem akan berhenti mencoba mengirimkannya untuk mencegah beban antrean abadi.

## 3. Long Outages (Gangguan Panjang)
**Keputusan:** Isolasi antrean menggunakan jadwal `next_retry_at`.
**Alasan:** Jika endpoint pelanggan mati berjam-jam, antreannya tidak akan memblokir pengiriman (*Head-of-line blocking*) ke pelanggan lain yang normal. Event yang gagal akan diberi stempel waktu `next_retry_at` di database dan ditendang keluar dari antrean utama, sehingga *worker* bisa fokus memproses event pelanggan lain yang jadwalnya sudah tiba.

## 4. Ordering
**Keputusan:** Urutan tidak dijamin (*No strict ordering*).
**Alasan:** Jika menjamin urutan mutlak, saat event pertama pelanggan gagal, semua event setelahnya harus ditahan. Ini akan menghancurkan prinsip penyelesaian *Long Outages* di atas. Keandalan (*reliability*) lebih diprioritaskan daripada urutan murni.

## Out of Scope & Simplification
- Menggunakan SQLite (*in-memory/local database*) tanpa PostgreSQL eksternal agar memenuhi syarat "One-line run command".
- Menggunakan *background task* asinkron dari FastAPI alih-alih Message Broker besar seperti RabbitMQ/Celery demi menjaga agar arsitektur tetap *Single-process service*.