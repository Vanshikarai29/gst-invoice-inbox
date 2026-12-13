CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, gstin TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients,
  filename TEXT NOT NULL, stored_name TEXT NOT NULL, status TEXT NOT NULL, error TEXT,
  uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL UNIQUE REFERENCES documents,
  supplier_name TEXT, supplier_gstin TEXT, buyer_gstin TEXT, invoice_number TEXT, invoice_date TEXT,
  place_of_supply TEXT, taxable_value TEXT, cgst TEXT, sgst TEXT, igst TEXT, round_off TEXT, total TEXT);
CREATE TABLE IF NOT EXISTS line_items(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices,
  description TEXT, hsn TEXT, quantity TEXT, rate TEXT, amount TEXT);
CREATE TABLE IF NOT EXISTS validation_results(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices,
  rule TEXT NOT NULL, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices,
  username TEXT NOT NULL, field TEXT NOT NULL, old_value TEXT, new_value TEXT,
  changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS user_clients(user_id INTEGER NOT NULL REFERENCES users,
  client_id INTEGER NOT NULL REFERENCES clients, PRIMARY KEY(user_id, client_id));
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
  expires INTEGER NOT NULL);
