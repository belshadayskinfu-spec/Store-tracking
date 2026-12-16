import csv
import io
import os
import shutil
import socket
import sqlite3
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from flask import Flask, Response, jsonify, redirect, render_template_string, request, url_for

APP_NAME = "StoreInventory"
CATEGORIES = ["General", "Groceries", "Apparel", "Electronics", "Home"]

STARTER_PRODUCTS = [
    ("GEN-NOTE-A5-BLK", "A5 Hardcover Notebook", "General", "Shelf A1", 24, 8, 2.50, 6.00),
    ("HOM-MUG-CER-WHT", "Ceramic Coffee Mug", "Home", "Shelf B2", 5, 6, 3.20, 8.50),
    ("APP-TEE-CTN-NVY", "Cotton Crew T-Shirt", "Apparel", "Rack C1", 14, 5, 7.00, 18.00),
    ("ELC-CBL-USBC-1M", "USB-C Braided Cable (1m)", "Electronics", "Bin D3", 2, 5, 3.00, 9.50),
]


def app_data_dir() -> Path:
    """Store data in the user's OS app-data directory so updates never erase it."""
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")

    folder = root / APP_NAME
    folder.mkdir(parents=True, exist_ok=True)
    return folder


DB_PATH = app_data_dir() / "store_inventory.db"
app = Flask(__name__)

SHARED_STYLES = """
  <style>
    :root {
      --bg: #f4f5f7;
      --surface: #ffffff;
      --ink: #111827;
      --muted: #6b7280;
      --line: #e5e7eb;
      --brand: #1d4ed8;
      --brand-dark: #1e40af;
      --ok-bg: #ecfdf5;
      --ok-ink: #065f46;
      --warn-bg: #fef2f2;
      --warn-ink: #991b1b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.45;
    }
    .page { max-width: 1240px; margin: 0 auto; padding: 1.25rem 1rem 3rem; }
    .topnav {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 0.75rem; background: var(--surface); border: 1px solid var(--line);
      border-radius: 12px; padding: 0.75rem 1rem; margin-bottom: 1.15rem;
    }
    .brand-title { font-weight: 800; font-size: 1.1rem; }
    .nav-links { display: flex; flex-wrap: wrap; gap: 0.4rem; }
    .nav-links a {
      text-decoration: none; color: var(--ink); font-weight: 600; font-size: 0.88rem;
      padding: 0.42rem 0.78rem; border-radius: 8px;
    }
    .nav-links a:hover { background: #f3f4f6; }
    .nav-links a.active { background: var(--brand); color: #fff; }
    .page-head {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline;
      gap: 0.5rem; margin-bottom: 1rem;
    }
    h1 { margin: 0; font-size: 1.4rem; }
    .hint { color: var(--muted); font-size: 0.84rem; }
    .cards {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
      gap: 0.8rem; margin-bottom: 1.15rem;
    }
    .card-stat {
      background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
      padding: 0.85rem 1rem;
    }
    .card-stat .k { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
    .card-stat .v { font-size: 1.4rem; font-weight: 700; margin-top: 0.2rem; }
    .panel {
      background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
      padding: 1rem 1.15rem; margin-bottom: 1.15rem;
    }
    .panel h2 { margin: 0 0 0.75rem; font-size: 1.02rem; }
    .form-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 0.65rem; align-items: end;
    }
    label { display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.8rem; font-weight: 600; color: #374151; }
    input, select {
      padding: 0.46rem 0.56rem; border: 1px solid #d1d5db; border-radius: 7px;
      font-size: 0.88rem; background: #fff; color: var(--ink); width: 100%;
    }
    button, .btn {
      display: inline-flex; align-items: center; justify-content: center;
      padding: 0.46rem 0.75rem; border: 1px solid #d1d5db; border-radius: 7px;
      font-size: 0.84rem; font-weight: 600; cursor: pointer; background: #f9fafb; color: var(--ink);
      text-decoration: none;
    }
    button:hover, .btn:hover { background: #e5e7eb; }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    button.primary, .btn.primary { background: var(--brand); border-color: var(--brand); color: #fff; }
    button.primary:hover, .btn.primary:hover { background: var(--brand-dark); }
    button.danger { background: #fee2e2; border-color: #fecaca; color: var(--warn-ink); }
    button.danger:hover { background: #fecaca; }
    button.sm { padding: 0.28rem 0.52rem; font-size: 0.78rem; }
    .bar {
      display: flex; flex-wrap: wrap; gap: 0.6rem; justify-content: space-between; align-items: center;
      margin-bottom: 0.8rem;
    }
    .filters { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
    .filters input[type="search"] { width: 230px; }
    .filters select { width: auto; }
    .inline-check { flex-direction: row; align-items: center; font-weight: 500; gap: 0.35rem; white-space: nowrap; }
    .inline-check input { width: auto; }
    .banner {
      padding: 0.65rem 0.9rem; border-radius: 8px; margin-bottom: 1rem; font-size: 0.88rem;
      border: 1px solid transparent;
    }
    .banner.ok { background: var(--ok-bg); color: var(--ok-ink); border-color: #a7f3d0; }
    .banner.error { background: var(--warn-bg); color: var(--warn-ink); border-color: #fecaca; }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; font-size: 0.87rem; }
    th, td { text-align: left; padding: 0.58rem 0.52rem; border-bottom: 1px solid var(--line); vertical-align: middle; }
    th { background: #f9fafb; font-size: 0.75rem; text-transform: uppercase; color: var(--muted); }
    tr.low td { background: #fffbeb; }
    .pill {
      display: inline-block; padding: 0.15rem 0.48rem; border-radius: 999px;
      font-size: 0.73rem; font-weight: 700; white-space: nowrap;
    }
    .pill.ok { background: var(--ok-bg); color: var(--ok-ink); }
    .pill.low { background: var(--warn-bg); color: var(--warn-ink); }
    .stepper { display: inline-flex; align-items: center; gap: 0.28rem; }
    .qty { min-width: 1.8rem; text-align: center; font-weight: 700; }
    .actions { display: inline-flex; gap: 0.32rem; align-items: center; }
    code { background: #f3f4f6; padding: 0.14rem 0.35rem; border-radius: 5px; font-size: 0.8rem; }
    .two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 1rem; }
    dialog {
      border: 1px solid var(--line); border-radius: 12px; padding: 1.2rem;
      max-width: 490px; width: 92%; box-shadow: 0 20px 35px rgba(0, 0, 0, 0.18);
    }
    dialog::backdrop { background: rgba(17, 24, 39, 0.45); }
    .edit-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.7rem; margin: 0.85rem 0 1rem; }
    .modal-buttons { display: flex; justify-content: flex-end; gap: 0.5rem; }
  </style>
"""

NAV_HTML = """
  <nav class="topnav">
    <div class="brand-title">Store Inventory &amp; Analytics</div>
    <div class="nav-links">
      <a href="{{ url_for('inventory_page') }}" class="{% if active_page == 'inventory' %}active{% endif %}">Inventory</a>
      <a href="{{ url_for('profit_page') }}" class="{% if active_page == 'profit' %}active{% endif %}">Profit</a>
      <a href="{{ url_for('reports_page') }}" class="{% if active_page == 'reports' %}active{% endif %}">Reports</a>
    </div>
  </nav>
"""

INVENTORY_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Inventory — Store Inventory &amp; Analytics</title>
  """ + SHARED_STYLES + """
</head>
<body>
  <div class="page">
    """ + NAV_HTML + """
    <div class="page-head">
      <h1>Inventory Tracking</h1>
      <div class="hint">Database: <code>{{ db_path }}</code></div>
    </div>

    {% if message %}<div class="banner {{ msg_type }}">{{ message }}</div>{% endif %}

    <section class="cards">
      <div class="card-stat"><div class="k">Tracked Products</div><div class="v">{{ stats.sku_count }}</div></div>
      <div class="card-stat"><div class="k">Units in Stock</div><div class="v">{{ stats.total_units }}</div></div>
      <div class="card-stat"><div class="k">Low-Stock Items</div><div class="v">{{ stats.low_stock_count }}</div></div>
      <div class="card-stat"><div class="k">Cost Value</div><div class="v">${{ "%.2f"|format(stats.cost_value) }}</div></div>
      <div class="card-stat"><div class="k">Retail Value</div><div class="v">${{ "%.2f"|format(stats.retail_value) }}</div></div>
    </section>

    <section class="panel">
      <h2>Add Store Item</h2>
      <form class="form-grid" method="post" action="{{ url_for('add_product') }}">
        <label>SKU<input type="text" name="sku" placeholder="GEN-ITEM-MAT-01" required /></label>
        <label>Product Name<input type="text" name="name" placeholder="Glass Storage Jar" required /></label>
        <label>
          Category
          <select name="category">
            {% for cat in categories %}<option value="{{ cat }}">{{ cat }}</option>{% endfor %}
          </select>
        </label>
        <label>Location<input type="text" name="location" placeholder="Shelf A2" required /></label>
        <label>Stock Qty<input type="number" name="quantity" min="0" value="10" required /></label>
        <label>Reorder At<input type="number" name="reorder_level" min="0" value="3" required /></label>
        <label>Unit Cost ($)<input type="number" name="unit_cost" min="0" step="0.01" value="0.00" required /></label>
        <label>Sell Price ($)<input type="number" name="sell_price" min="0" step="0.01" value="0.00" required /></label>
        <div><button type="submit" class="primary" style="width:100%;">Add Item</button></div>
      </form>
    </section>

    <section class="panel">
      <div class="bar">
        <form class="filters" method="get" action="{{ url_for('inventory_page') }}">
          <input type="search" name="q" value="{{ q }}" placeholder="Search SKU, name, location..." />
          <select name="category">
            <option value="">All Categories</option>
            {% for cat in categories %}
            <option value="{{ cat }}" {% if category == cat %}selected{% endif %}>{{ cat }}</option>
            {% endfor %}
          </select>
          <label class="inline-check">
            <input type="checkbox" name="low_only" value="1" {% if low_only %}checked{% endif %} />
            Low stock only
          </label>
          <button type="submit" class="primary">Filter</button>
          <a class="btn" href="{{ url_for('inventory_page') }}">Reset</a>
        </form>
        <div class="hint">{{ items|length }} shown</div>
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>SKU</th><th>Product</th><th>Category</th><th>Location</th>
              <th>Stock</th><th>Reorder</th><th>Unit Cost</th><th>Sell Price</th>
              <th>Status</th><th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {% for item in items %}
            {% set is_low = item["quantity"] <= item["reorder_level"] %}
            <tr class="{% if is_low %}low{% endif %}">
              <td><code>{{ item["sku"] }}</code></td>
              <td><strong>{{ item["name"] }}</strong></td>
              <td>{{ item["category"] }}</td>
              <td>{{ item["location"] }}</td>
              <td>
                <div class="stepper">
                  <form method="post" action="{{ url_for('adjust_stock', item_id=item['id']) }}" style="display:inline;">
                    <input type="hidden" name="delta" value="-1" />
                    <button type="submit" class="sm" {% if item["quantity"] <= 0 %}disabled{% endif %}>-1</button>
                  </form>
                  <span class="qty">{{ item["quantity"] }}</span>
                  <form method="post" action="{{ url_for('adjust_stock', item_id=item['id']) }}" style="display:inline;">
                    <input type="hidden" name="delta" value="1" />
                    <button type="submit" class="sm">+1</button>
                  </form>
                </div>
              </td>
              <td>{{ item["reorder_level"] }}</td>
              <td>${{ "%.2f"|format(item["unit_cost"]) }}</td>
              <td>${{ "%.2f"|format(item["sell_price"]) }}</td>
              <td>
                {% if is_low %}<span class="pill low">Low Stock</span>
                {% else %}<span class="pill ok">In Stock</span>{% endif %}
              </td>
              <td>
                <div class="actions">
                  <button type="button" class="sm" onclick='openEdit({{ item | tojson }})'>Edit</button>
                  <form method="post" action="{{ url_for('delete_product', item_id=item['id']) }}" onsubmit="return confirm('Delete {{ item[\"sku\"] }}?');">
                    <button type="submit" class="sm danger">Delete</button>
                  </form>
                </div>
              </td>
            </tr>
            {% else %}
            <tr><td colspan="10" style="text-align:center; color:var(--muted); padding:1.5rem;">No products match your filter.</td></tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </section>
  </div>

  <dialog id="editModal">
    <form method="post" id="editForm">
      <h2 style="margin:0;">Edit <span id="editSku"></span></h2>
      <div class="edit-grid">
        <label style="grid-column: span 2;">Product Name<input type="text" name="name" id="editName" required /></label>
        <label>
          Category
          <select name="category" id="editCategory">
            {% for cat in categories %}<option value="{{ cat }}">{{ cat }}</option>{% endfor %}
          </select>
        </label>
        <label>Location<input type="text" name="location" id="editLocation" required /></label>
        <label>Stock Qty<input type="number" name="quantity" id="editQuantity" min="0" required /></label>
        <label>Reorder At<input type="number" name="reorder_level" id="editReorder" min="0" required /></label>
        <label>Unit Cost ($)<input type="number" name="unit_cost" id="editCost" min="0" step="0.01" required /></label>
        <label>Sell Price ($)<input type="number" name="sell_price" id="editPrice" min="0" step="0.01" required /></label>
      </div>
      <div class="modal-buttons">
        <button type="button" onclick="document.getElementById('editModal').close()">Cancel</button>
        <button type="submit" class="primary">Save</button>
      </div>
    </form>
  </dialog>

  <script>
    function openEdit(item) {
      document.getElementById("editForm").action = "/products/" + item.id + "/edit";
      document.getElementById("editSku").textContent = item.sku;
      document.getElementById("editName").value = item.name;
      document.getElementById("editCategory").value = item.category;
      document.getElementById("editLocation").value = item.location;
      document.getElementById("editQuantity").value = item.quantity;
      document.getElementById("editReorder").value = item.reorder_level;
      document.getElementById("editCost").value = Number(item.unit_cost).toFixed(2);
      document.getElementById("editPrice").value = Number(item.sell_price).toFixed(2);
      document.getElementById("editModal").showModal();
    }
  </script>
</body>
</html>
"""

PROFIT_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Profit — Store Inventory &amp; Analytics</title>
  """ + SHARED_STYLES + """
</head>
<body>
  <div class="page">
    """ + NAV_HTML + """
    <div class="page-head">
      <h1>Profit &amp; Cashflow Tracking</h1>
      <div class="hint">Gross profit uses each item's cost vs. sale price at checkout.</div>
    </div>

    {% if message %}<div class="banner {{ msg_type }}">{{ message }}</div>{% endif %}

    <section class="cards">
      <div class="card-stat"><div class="k">Total Sales Revenue</div><div class="v">${{ "%.2f"|format(pnl.revenue) }}</div></div>
      <div class="card-stat"><div class="k">Cost of Goods Sold</div><div class="v">${{ "%.2f"|format(pnl.cogs) }}</div></div>
      <div class="card-stat"><div class="k">Gross Profit</div><div class="v">${{ "%.2f"|format(pnl.gross_profit) }}</div></div>
      <div class="card-stat"><div class="k">Store Expenses</div><div class="v">${{ "%.2f"|format(pnl.expenses) }}</div></div>
      <div class="card-stat"><div class="k">Net Profit</div><div class="v">${{ "%.2f"|format(pnl.net_profit) }}</div></div>
    </section>

    <div class="two-col">
      <section class="panel">
        <h2>Record a Sale</h2>
        <form class="form-grid" method="post" action="{{ url_for('record_sale') }}">
          <label style="grid-column: span 2;">
            Product (Stock Available)
            <select name="product_id" required>
              {% for p in products %}
              <option value="{{ p['id'] }}">
                {{ p["sku"] }} — {{ p["name"] }} ({{ p["quantity"] }} left @ ${{ "%.2f"|format(p["sell_price"]) }})
              </option>
              {% endfor %}
            </select>
          </label>
          <label>Qty Sold<input type="number" name="qty_sold" min="1" value="1" required /></label>
          <label>Sale Price / Unit ($)<input type="number" name="sale_price" min="0" step="0.01" placeholder="Uses sell price if blank" /></label>
          <div style="grid-column: span 2;"><button type="submit" class="primary" style="width:100%;">Log Sale &amp; Deduct Stock</button></div>
        </form>
      </section>

      <section class="panel">
        <h2>Record Store Expense</h2>
        <form class="form-grid" method="post" action="{{ url_for('record_expense') }}">
          <label>Expense Title<input type="text" name="title" placeholder="Monthly Rent / Bags / Delivery" required /></label>
          <label>Amount ($)<input type="number" name="amount" min="0.01" step="0.01" required /></label>
          <div style="grid-column: span 2;"><button type="submit" style="width:100%;">Add Expense</button></div>
        </form>
      </section>
    </div>

    <div class="two-col">
      <section class="panel">
        <h2>Recent Sales</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Date</th><th>Item</th><th>Qty</th><th>Revenue</th><th>Profit</th></tr></thead>
            <tbody>
              {% for s in sales %}
              <tr>
                <td>{{ s["sold_at"][:10] }}</td>
                <td><strong>{{ s["product_name"] }}</strong><br><span class="hint">{{ s["sku"] }}</span></td>
                <td>{{ s["qty_sold"] }}</td>
                <td>${{ "%.2f"|format(s["revenue"]) }}</td>
                <td><strong>${{ "%.2f"|format(s["profit"]) }}</strong></td>
              </tr>
              {% else %}
              <tr><td colspan="5" style="text-align:center; color:var(--muted); padding:1.2rem;">No sales recorded yet.</td></tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <h2>Recent Expenses</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Date</th><th>Expense</th><th>Amount</th><th>Action</th></tr></thead>
            <tbody>
              {% for e in expenses %}
              <tr>
                <td>{{ e["spent_at"][:10] }}</td>
                <td>{{ e["title"] }}</td>
                <td>${{ "%.2f"|format(e["amount"]) }}</td>
                <td>
                  <form method="post" action="{{ url_for('delete_expense', expense_id=e['id']) }}">
                    <button type="submit" class="sm danger">Remove</button>
                  </form>
                </td>
              </tr>
              {% else %}
              <tr><td colspan="4" style="text-align:center; color:var(--muted); padding:1.2rem;">No expenses recorded yet.</td></tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </div>
</body>
</html>
"""

REPORTS_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Reports — Store Inventory &amp; Analytics</title>
  """ + SHARED_STYLES + """
</head>
<body>
  <div class="page">
    """ + NAV_HTML + """
    <div class="page-head">
      <h1>Business Reports &amp; Exports</h1>
      <div class="bar" style="margin:0; gap:0.45rem;">
        <a class="btn primary" href="{{ url_for('export_csv', kind='inventory') }}">Export Inventory CSV</a>
        <a class="btn" href="{{ url_for('export_csv', kind='sales') }}">Export Sales CSV</a>
        <a class="btn" href="{{ url_for('export_csv', kind='expenses') }}">Export Expenses CSV</a>
      </div>
    </div>

    <section class="cards">
      <div class="card-stat"><div class="k">Potential Markup Gain</div><div class="v">${{ "%.2f"|format(potential_gain) }}</div></div>
      <div class="card-stat"><div class="k">Realized Gross Profit</div><div class="v">${{ "%.2f"|format(pnl.gross_profit) }}</div></div>
      <div class="card-stat"><div class="k">Realized Net Profit</div><div class="v">${{ "%.2f"|format(pnl.net_profit) }}</div></div>
      <div class="card-stat"><div class="k">Items Needing Restock</div><div class="v">{{ low_items|length }}</div></div>
    </section>

    <div class="two-col">
      <section class="panel">
        <h2>Category Breakdown</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Category</th><th>SKUs</th><th>Units</th><th>Cost Value</th><th>Retail Value</th></tr></thead>
            <tbody>
              {% for row in by_category %}
              <tr>
                <td><strong>{{ row["category"] }}</strong></td>
                <td>{{ row["sku_count"] }}</td>
                <td>{{ row["units"] }}</td>
                <td>${{ "%.2f"|format(row["cost_val"]) }}</td>
                <td>${{ "%.2f"|format(row["retail_val"]) }}</td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <h2>Low-Stock Restock List</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>SKU</th><th>Product</th><th>On Hand</th><th>Reorder At</th><th>Suggested Order</th></tr></thead>
            <tbody>
              {% for item in low_items %}
              {% set suggest = (item["reorder_level"] * 2) - item["quantity"] %}
              <tr class="low">
                <td><code>{{ item["sku"] }}</code></td>
                <td><strong>{{ item["name"] }}</strong></td>
                <td>{{ item["quantity"] }}</td>
                <td>{{ item["reorder_level"] }}</td>
                <td><strong>{{ suggest if suggest > 0 else 1 }}</strong></td>
              </tr>
              {% else %}
              <tr><td colspan="5" style="text-align:center; color:var(--muted); padding:1.2rem;">All items are above reorder levels.</td></tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </div>
</body>
</html>
"""


def connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    legacy_db = Path(__file__).resolve().parent / "store_inventory.db"
    if not DB_PATH.exists() and legacy_db.exists() and legacy_db != DB_PATH:
        shutil.copy2(legacy_db, DB_PATH)

    with connect_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                location TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
                reorder_level INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
                unit_cost REAL NOT NULL DEFAULT 0.0 CHECK (unit_cost >= 0),
                sell_price REAL NOT NULL DEFAULT 0.0 CHECK (sell_price >= 0)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                sku TEXT NOT NULL,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                qty_sold INTEGER NOT NULL CHECK (qty_sold > 0),
                unit_cost REAL NOT NULL CHECK (unit_cost >= 0),
                sale_price REAL NOT NULL CHECK (sale_price >= 0),
                revenue REAL NOT NULL CHECK (revenue >= 0),
                profit REAL NOT NULL,
                sold_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                amount REAL NOT NULL CHECK (amount > 0),
                spent_at TEXT NOT NULL
            )
            """
        )
        if conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"] == 0:
            conn.executemany(
                """
                INSERT INTO products (sku, name, category, location, quantity, reorder_level, unit_cost, sell_price)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                STARTER_PRODUCTS,
            )
        conn.commit()


def clean_sku(raw: str) -> str:
    return raw.strip().upper()


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def inventory_stats(conn: sqlite3.Connection) -> dict:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS sku_count,
            COALESCE(SUM(quantity), 0) AS total_units,
            COALESCE(SUM(CASE WHEN quantity <= reorder_level THEN 1 ELSE 0 END), 0) AS low_stock_count,
            COALESCE(SUM(quantity * unit_cost), 0.0) AS cost_value,
            COALESCE(SUM(quantity * sell_price), 0.0) AS retail_value
        FROM products
        """
    ).fetchone()
    return dict(row)


def pnl_stats(conn: sqlite3.Connection) -> dict:
    sales_row = conn.execute(
        """
        SELECT
            COALESCE(SUM(revenue), 0.0) AS revenue,
            COALESCE(SUM(qty_sold * unit_cost), 0.0) AS cogs,
            COALESCE(SUM(profit), 0.0) AS gross_profit
        FROM sales
        """
    ).fetchone()
    expenses_val = conn.execute("SELECT COALESCE(SUM(amount), 0.0) AS total FROM expenses").fetchone()["total"]
    revenue = float(sales_row["revenue"])
    cogs = float(sales_row["cogs"])
    gross_profit = float(sales_row["gross_profit"])
    expenses = float(expenses_val)
    return {
        "revenue": revenue,
        "cogs": cogs,
        "gross_profit": gross_profit,
        "expenses": expenses,
        "net_profit": gross_profit - expenses,
    }


@app.get("/")
def inventory_page():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    low_only = request.args.get("low_only") == "1"
    message = request.args.get("msg", "").strip()
    msg_type = request.args.get("msg_type", "ok").strip()

    filters, params = [], []
    if q:
        like = f"%{q}%"
        filters.append("(sku LIKE ? OR name LIKE ? OR location LIKE ?)")
        params.extend([like, like, like])
    if category in CATEGORIES:
        filters.append("category = ?")
        params.append(category)
    if low_only:
        filters.append("quantity <= reorder_level")

    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    with connect_db() as conn:
        items = [dict(r) for r in conn.execute(f"SELECT * FROM products {where} ORDER BY sku ASC", params).fetchall()]
        stats = inventory_stats(conn)

    return render_template_string(
        INVENTORY_HTML,
        active_page="inventory",
        items=items,
        stats=stats,
        categories=CATEGORIES,
        q=q,
        category=category,
        low_only=low_only,
        message=message,
        msg_type=msg_type,
        db_path=str(DB_PATH),
    )


@app.post("/products")
def add_product():
    sku = clean_sku(request.form.get("sku", ""))
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "General").strip()
    location = request.form.get("location", "").strip()

    try:
        quantity = int(request.form.get("quantity", "0"))
        reorder_level = int(request.form.get("reorder_level", "0"))
        unit_cost = float(request.form.get("unit_cost", "0"))
        sell_price = float(request.form.get("sell_price", "0"))
    except ValueError:
        return redirect(url_for("inventory_page", msg="Check your numbers—quantities and prices must be valid.", msg_type="error"))

    if not sku or not name or not location:
        return redirect(url_for("inventory_page", msg="SKU, product name, and location are required.", msg_type="error"))
    if category not in CATEGORIES:
        category = "General"
    if min(quantity, reorder_level, unit_cost, sell_price) < 0:
        return redirect(url_for("inventory_page", msg="Values cannot be negative.", msg_type="error"))

    try:
        with connect_db() as conn:
            conn.execute(
                """
                INSERT INTO products (sku, name, category, location, quantity, reorder_level, unit_cost, sell_price)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sku, name, category, location, quantity, reorder_level, unit_cost, sell_price),
            )
            conn.commit()
    except sqlite3.IntegrityError:
        return redirect(url_for("inventory_page", msg=f"SKU '{sku}' already exists.", msg_type="error"))

    return redirect(url_for("inventory_page", msg=f"Added {sku}.", msg_type="ok"))


@app.post("/products/<int:item_id>/edit")
def edit_product(item_id: int):
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "General").strip()
    location = request.form.get("location", "").strip()

    try:
        quantity = int(request.form.get("quantity", "0"))
        reorder_level = int(request.form.get("reorder_level", "0"))
        unit_cost = float(request.form.get("unit_cost", "0"))
        sell_price = float(request.form.get("sell_price", "0"))
    except ValueError:
        return redirect(url_for("inventory_page", msg="Invalid number in edit form.", msg_type="error"))

    if not name or not location:
        return redirect(url_for("inventory_page", msg="Product name and location are required.", msg_type="error"))
    if category not in CATEGORIES:
        category = "General"
    if min(quantity, reorder_level, unit_cost, sell_price) < 0:
        return redirect(url_for("inventory_page", msg="Values cannot be negative.", msg_type="error"))

    with connect_db() as conn:
        row = conn.execute("SELECT sku FROM products WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return redirect(url_for("inventory_page", msg="Item not found.", msg_type="error"))
        conn.execute(
            """
            UPDATE products
            SET name = ?, category = ?, location = ?, quantity = ?, reorder_level = ?, unit_cost = ?, sell_price = ?
            WHERE id = ?
            """,
            (name, category, location, quantity, reorder_level, unit_cost, sell_price, item_id),
        )
        conn.commit()

    return redirect(url_for("inventory_page", msg=f"Updated {row['sku']}.", msg_type="ok"))


@app.post("/products/<int:item_id>/adjust")
def adjust_stock(item_id: int):
    try:
        delta = int(request.form.get("delta", "0"))
    except ValueError:
        return redirect(url_for("inventory_page", msg="Invalid stock change.", msg_type="error"))

    with connect_db() as conn:
        row = conn.execute("SELECT sku, quantity FROM products WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return redirect(url_for("inventory_page", msg="Item not found.", msg_type="error"))
        new_qty = row["quantity"] + delta
        if new_qty < 0:
            return redirect(url_for("inventory_page", msg=f"{row['sku']} stock cannot go below 0.", msg_type="error"))
        conn.execute("UPDATE products SET quantity = ? WHERE id = ?", (new_qty, item_id))
        conn.commit()

    return redirect(url_for("inventory_page", msg=f"{row['sku']} stock is now {new_qty}.", msg_type="ok"))


@app.post("/products/<int:item_id>/delete")
def delete_product(item_id: int):
    with connect_db() as conn:
        row = conn.execute("SELECT sku FROM products WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return redirect(url_for("inventory_page", msg="Item not found.", msg_type="error"))
        conn.execute("DELETE FROM products WHERE id = ?", (item_id,))
        conn.commit()

    return redirect(url_for("inventory_page", msg=f"Deleted {row['sku']}.", msg_type="ok"))


@app.get("/profit")
def profit_page():
    message = request.args.get("msg", "").strip()
    msg_type = request.args.get("msg_type", "ok").strip()

    with connect_db() as conn:
        pnl = pnl_stats(conn)
        products = [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY sku ASC").fetchall()]
        sales = [dict(r) for r in conn.execute("SELECT * FROM sales ORDER BY id DESC LIMIT 30").fetchall()]
        expenses = [dict(r) for r in conn.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT 30").fetchall()]

    return render_template_string(
        PROFIT_HTML,
        active_page="profit",
        pnl=pnl,
        products=products,
        sales=sales,
        expenses=expenses,
        message=message,
        msg_type=msg_type,
    )


@app.post("/sales")
def record_sale():
    try:
        product_id = int(request.form.get("product_id", "0"))
        qty_sold = int(request.form.get("qty_sold", "0"))
        raw_price = request.form.get("sale_price", "").strip()
    except ValueError:
        return redirect(url_for("profit_page", msg="Invalid sale input.", msg_type="error"))

    if qty_sold <= 0:
        return redirect(url_for("profit_page", msg="Quantity sold must be at least 1.", msg_type="error"))

    with connect_db() as conn:
        prod = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not prod:
            return redirect(url_for("profit_page", msg="Product not found.", msg_type="error"))
        if prod["quantity"] < qty_sold:
            return redirect(
                url_for("profit_page", msg=f"Only {prod['quantity']} unit(s) of {prod['sku']} in stock.", msg_type="error")
            )

        try:
            sale_price = float(raw_price) if raw_price else float(prod["sell_price"])
        except ValueError:
            return redirect(url_for("profit_page", msg="Sale price must be a valid number.", msg_type="error"))
        if sale_price < 0:
            return redirect(url_for("profit_page", msg="Sale price cannot be negative.", msg_type="error"))

        unit_cost = float(prod["unit_cost"])
        revenue = qty_sold * sale_price
        profit = revenue - (qty_sold * unit_cost)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        conn.execute("UPDATE products SET quantity = quantity - ? WHERE id = ?", (qty_sold, product_id))
        conn.execute(
            """
            INSERT INTO sales (product_id, sku, product_name, category, qty_sold, unit_cost, sale_price, revenue, profit, sold_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (product_id, prod["sku"], prod["name"], prod["category"], qty_sold, unit_cost, sale_price, revenue, profit, now_str),
        )
        conn.commit()

    return redirect(url_for("profit_page", msg=f"Recorded sale of {qty_sold}x {prod['sku']} (${profit:.2f} profit).", msg_type="ok"))


@app.post("/expenses")
def record_expense():
    title = request.form.get("title", "").strip()
    try:
        amount = float(request.form.get("amount", "0"))
    except ValueError:
        return redirect(url_for("profit_page", msg="Expense amount must be a valid number.", msg_type="error"))

    if not title or amount <= 0:
        return redirect(url_for("profit_page", msg="Enter an expense title and an amount above 0.", msg_type="error"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    with connect_db() as conn:
        conn.execute("INSERT INTO expenses (title, amount, spent_at) VALUES (?, ?, ?)", (title, amount, now_str))
        conn.commit()

    return redirect(url_for("profit_page", msg=f"Added expense: {title} (${amount:.2f}).", msg_type="ok"))


@app.post("/expenses/<int:expense_id>/delete")
def delete_expense(expense_id: int):
    with connect_db() as conn:
        conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        conn.commit()
    return redirect(url_for("profit_page", msg="Expense removed.", msg_type="ok"))


@app.get("/reports")
def reports_page():
    with connect_db() as conn:
        inv = inventory_stats(conn)
        pnl = pnl_stats(conn)
        by_category = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    category,
                    COUNT(*) AS sku_count,
                    COALESCE(SUM(quantity), 0) AS units,
                    COALESCE(SUM(quantity * unit_cost), 0.0) AS cost_val,
                    COALESCE(SUM(quantity * sell_price), 0.0) AS retail_val
                FROM products
                GROUP BY category
                ORDER BY category ASC
                """
            ).fetchall()
        ]
        low_items = [
            dict(r)
            for r in conn.execute("SELECT * FROM products WHERE quantity <= reorder_level ORDER BY sku ASC").fetchall()
        ]

    potential_gain = float(inv["retail_value"]) - float(inv["cost_value"])
    return render_template_string(
        REPORTS_HTML,
        active_page="reports",
        inv=inv,
        pnl=pnl,
        potential_gain=potential_gain,
        by_category=by_category,
        low_items=low_items,
    )


@app.get("/export/<kind>.csv")
def export_csv(kind: str):
    buf = io.StringIO()
    writer = csv.writer(buf)

    with connect_db() as conn:
        if kind == "sales":
            writer.writerow(["Date", "SKU", "Product", "Category", "Qty Sold", "Unit Cost", "Sale Price", "Revenue", "Profit"])
            for r in conn.execute("SELECT * FROM sales ORDER BY id DESC").fetchall():
                writer.writerow([r["sold_at"], r["sku"], r["product_name"], r["category"], r["qty_sold"], f"{r['unit_cost']:.2f}", f"{r['sale_price']:.2f}", f"{r['revenue']:.2f}", f"{r['profit']:.2f}"])
        elif kind == "expenses":
            writer.writerow(["Date", "Expense", "Amount"])
            for r in conn.execute("SELECT * FROM expenses ORDER BY id DESC").fetchall():
                writer.writerow([r["spent_at"], r["title"], f"{r['amount']:.2f}"])
        else:
            kind = "inventory"
            writer.writerow(["SKU", "Product", "Category", "Location", "Stock", "Reorder Level", "Unit Cost", "Sell Price"])
            for r in conn.execute("SELECT * FROM products ORDER BY sku ASC").fetchall():
                writer.writerow([r["sku"], r["name"], r["category"], r["location"], r["quantity"], r["reorder_level"], f"{r['unit_cost']:.2f}", f"{r['sell_price']:.2f}"])

    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=store_{kind}.csv"},
    )


@app.get("/api/summary")
def api_summary():
    with connect_db() as conn:
        return jsonify({"inventory": inventory_stats(conn), "pnl": pnl_stats(conn)})


def wait_until_ready(url: str, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except Exception:
            time.sleep(0.1)


if __name__ == "__main__":
    init_db()
    port = free_port()
    url = f"http://127.0.0.1:{port}"

    threading.Thread(
        target=lambda: app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False),
        daemon=True,
    ).start()
    wait_until_ready(f"{url}/api/summary")

    try:
        import webview

        webview.create_window("Store Inventory & Analytics", url, width=1280, height=820, min_size=(960, 640))
        webview.start()
    except ImportError:
        import webbrowser

        webbrowser.open(url)
        threading.Event().wait()