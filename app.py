"""
Cinema & Theater Concession Stand System (Project 18)
Run:  pip install streamlit pandas segno
      streamlit run app.py
"""
import json
import math
import os
import threading
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import pandas as pd
import segno
import streamlit as st

DATA_FILE = "data.json"
LOW_STOCK = 10
SITE_URL = st.context.headers.get("Origin") or "https://ahmedabdllah309-bit-cinema-concession-stand-app-sas7uk.streamlit.app"
ICONS = {"Popcorn": "🍿", "Cola": "🥤", "Nachos": "🧀", "Water": "💧", "Chocolate": "🍫"}

DEFAULT_DATA = {
    "items": {
        "Popcorn": {"price": 40, "stock": 50},
        "Cola": {"price": 25, "stock": 60},
        "Nachos": {"price": 45, "stock": 30},
        "Water": {"price": 10, "stock": 80},
        "Chocolate": {"price": 20, "stock": 40},
    },
    "combos": {
        "Movie Combo": {"items": {"Popcorn": 1, "Cola": 1}, "price": 55},
        "Family Combo": {"items": {"Popcorn": 2, "Cola": 2, "Nachos": 1}, "price": 140},
    },
    "sales": [],
}


# ---------- Data layer ----------
@st.cache_resource
def get_lock():
    """One lock shared by all users: only one of them can touch the file at a time."""
    return threading.RLock()


def load_data():
    with get_lock():
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return json.loads(json.dumps(DEFAULT_DATA))


def save_data(data):
    with get_lock():
        with open(DATA_FILE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(DATA_FILE + ".tmp", DATA_FILE)


# ---------- Business logic ----------
def line_price(line, data):
    source = data["items"] if line["type"] == "item" else data["combos"]
    return source[line["name"]]["price"] * line["qty"]


def cart_total(cart, data):
    return sum(line_price(line, data) for line in cart)


def required_stock(cart, data):
    """Open every combo and count how many of each item we need."""
    need = {}
    for line in cart:
        if line["type"] == "item":
            need[line["name"]] = need.get(line["name"], 0) + line["qty"]
        else:
            for item, q in data["combos"][line["name"]]["items"].items():
                need[item] = need.get(item, 0) + q * line["qty"]
    return need


def add_line(cart, kind, name, qty=1):
    """Add to an existing line if there is one, otherwise make a new line."""
    for line in cart:
        if line["type"] == kind and line["name"] == name:
            line["qty"] += qty
            return
    cart.append({"type": kind, "name": name, "qty": qty})


def combo_saving(name, data):
    combo = data["combos"][name]
    separate = sum(data["items"][i]["price"] * q for i, q in combo["items"].items())
    return separate - combo["price"]


def smart_cart(cart, data):
    """Swap single items for combos when that is cheaper. Biggest saving goes first."""
    singles = {line["name"]: line["qty"] for line in cart if line["type"] == "item"}
    new_cart = [dict(line) for line in cart if line["type"] == "combo"]
    for name in sorted(data["combos"], key=lambda n: combo_saving(n, data), reverse=True):
        if combo_saving(name, data) <= 0:
            continue
        parts = data["combos"][name]["items"]
        times = min(singles.get(i, 0) // q for i, q in parts.items())
        if times > 0:
            add_line(new_cart, "combo", name, times)
            for i, q in parts.items():
                singles[i] -= q * times
    for name, qty in singles.items():
        if qty > 0:
            add_line(new_cart, "item", name, qty)
    return new_cart


def checkout(cart):
    if not cart:
        raise ValueError("Cart is empty.")
    with get_lock():
        data = load_data()  # newest stock, another cashier may have just sold something
        need = required_stock(cart, data)
        for item, q in need.items():
            if data["items"][item]["stock"] < q:
                raise ValueError(f"Not enough stock for {item} (available: {data['items'][item]['stock']}).")
        for item, q in need.items():  # automatic inventory reduction
            data["items"][item]["stock"] -= q
        sale = {
            "id": len(data["sales"]) + 1,
            "time": datetime.now(ZoneInfo("Africa/Cairo")).strftime("%Y-%m-%d %H:%M:%S"),
            "lines": ", ".join(f"{line['qty']}x {line['name']}" for line in cart),
            "items": need,
            "total": cart_total(cart, data),
        }
        data["sales"].append(sale)
        save_data(data)
    sale["detail"] = [(line["qty"], line["name"], line_price(line, data)) for line in cart]
    return sale


def restock(item, qty):
    with get_lock():
        data = load_data()
        data["items"][item]["stock"] += qty
        save_data(data)


def add_item(name, price, stock):
    name, price, stock = name.strip(), float(price), int(stock)
    if not name:
        raise ValueError("Name is required.")
    if not math.isfinite(price) or price <= 0 or stock < 0:
        raise ValueError("Price must be greater than 0 and stock cannot be negative.")
    with get_lock():
        data = load_data()
        if name in data["items"]:
            raise ValueError("Item already exists.")
        data["items"][name] = {"price": price, "stock": stock}
        save_data(data)


def add_combo(name, items, price):
    name, price = name.strip(), float(price)
    if not name or not items:
        raise ValueError("Name and at least one item are required.")
    if not math.isfinite(price) or price <= 0:
        raise ValueError("Price must be greater than 0.")
    with get_lock():
        data = load_data()
        if name in data["combos"]:
            raise ValueError("Combo already exists.")
        data["combos"][name] = {"items": {i: 1 for i in items}, "price": price}
        save_data(data)


# ---------- Look ----------
STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Anton&display=swap');
.block-container {padding-top: 3.5rem; max-width: 1200px;}
.marquee {background: #F2B632; padding: 14px; border-radius: 10px; margin-bottom: 10px;
  background-image: radial-gradient(circle, #FFF6D8 32%, transparent 36%);
  background-size: 22px 22px; background-repeat: round; animation: bulbs 1.2s steps(2) infinite;}
@keyframes bulbs {50% {background-color: #B3261E;}}
.board {background: #FBF3E2; color: #1B0D10; text-align: center; padding: 18px 12px; border-radius: 4px;}
.board b {display: block; font: 400 clamp(1.7rem, 5vw, 3.2rem)/1.15 Anton, Impact, sans-serif;}
.board span {color: #B3261E; font-weight: 700;}
.icon {font-size: 2.6rem; line-height: 1.2;}
.ticket {background: #FBF3E2; color: #1B0D10; padding: 18px; border-radius: 8px;
  font-family: ui-monospace, Consolas, monospace; font-size: .9rem;}
.ticket h4 {margin: 0; padding: 0; text-align: center; color: #B3261E;}
.ticket div {display: flex; justify-content: space-between; gap: 12px;}
.ticket .sum {border-top: 2px dashed #1B0D10; margin-top: 10px; padding-top: 10px; font-weight: 700; font-size: 1.1rem;}
[data-testid="stBaseButton-primary"]:not(:disabled) p {color: #1B0D10; font-weight: 700;}
@media (max-width: 640px) {
  .st-key-snacks [data-testid="stHorizontalBlock"], .st-key-combos [data-testid="stHorizontalBlock"],
  .st-key-cart [data-testid="stHorizontalBlock"] {flex-wrap: nowrap; gap: .5rem;}
  .st-key-snacks [data-testid="stColumn"], .st-key-combos [data-testid="stColumn"],
  .st-key-cart [data-testid="stColumn"] {min-width: 0;}
}
@media (prefers-reduced-motion: reduce) {.marquee {animation: none;}}
</style>
"""


def icon(name):
    return ICONS.get(name, "🍽️")


def ticket_html(sale):
    rows = "".join(
        f"<div><span>{q}x {escape(name)}</span><span>{price:g} EGP</span></div>" for q, name, price in sale["detail"]
    )
    return (
        f"<div class='ticket'><h4>TICKET #{sale['id']}</h4><div><span>{sale['time']}</span></div><br>"
        f"{rows}<div class='sum'><span>TOTAL</span><span>{sale['total']:g} EGP</span></div></div>"
    )


# ---------- Pages ----------
def pos_page(data):
    cart = st.session_state.cart
    left, right = st.columns([2, 1], gap="large")
    with left:
        st.subheader("Snacks")
        snacks = st.container(key="snacks")
        for i, (name, item) in enumerate(data["items"].items()):
            if i % 3 == 0:  # start a new row after every 3 cards
                columns = snacks.columns(3)
            with columns[i % 3].container(border=True):
                st.markdown(f"<div class='icon'>{icon(name)}</div>", unsafe_allow_html=True)
                st.markdown(f"**{name}**  \n{item['price']:g} EGP, {item['stock']} left")
                if st.button("Add", key=f"add_{name}", width="stretch", disabled=item["stock"] == 0):
                    add_line(cart, "item", name)
                    st.rerun()
        st.subheader("Combos")
        combos = st.container(key="combos")
        for i, (name, combo) in enumerate(data["combos"].items()):
            if i % 2 == 0:
                columns = combos.columns(2)
            with columns[i % 2].container(border=True):
                st.markdown(f"<div class='icon'>{''.join(icon(x) for x in combo['items'])}</div>", unsafe_allow_html=True)
                parts = " + ".join(f"{q} {x}" for x, q in combo["items"].items())
                st.markdown(f"**{name}**  \n{parts}  \n{combo['price']:g} EGP")
                if st.button("Add", key=f"combo_{name}", width="stretch"):
                    add_line(cart, "combo", name)
                    st.rerun()

    with right:
        st.subheader("Cart")
        if not cart:
            st.caption("Add a snack to start an order.")
        rows = st.container(key="cart")
        for i, line in enumerate(cart):
            text, minus = rows.columns([4, 1], vertical_alignment="center")
            text.write(f"{line['qty']}x {line['name']}: {line_price(line, data):g} EGP")
            if minus.button("➖", key=f"minus_{i}", help="Remove one"):
                line["qty"] -= 1
                if line["qty"] == 0:
                    cart.pop(i)
                st.rerun()
        better = smart_cart(cart, data)
        saving = cart_total(cart, data) - cart_total(better, data)
        if saving > 0:
            st.info(f"💡 These items are cheaper as a combo. Save {saving:g} EGP.")
            if st.button("Apply the combo", width="stretch"):
                st.session_state.cart = better
                st.rerun()
        st.markdown(f"### Total: {cart_total(cart, data):g} EGP")
        if st.button("Checkout", type="primary", width="stretch", disabled=not cart):
            try:
                st.session_state.ticket = checkout(cart)
                st.session_state.cart = []
                st.session_state.party = True
                st.rerun()
            except (ValueError, OSError) as e:
                st.error(str(e))
        if cart and st.button("Clear cart", width="stretch"):
            st.session_state.cart = []
            st.rerun()
        if "ticket" in st.session_state and not cart:
            st.markdown(ticket_html(st.session_state.ticket), unsafe_allow_html=True)
        if st.session_state.pop("party", False):
            st.balloons()


@st.fragment(run_every=3)  # this part refreshes itself every 3 seconds
def live_page():
    data = load_data()
    sales = pd.DataFrame(data["sales"])
    info, code = st.columns([2, 1], gap="large")
    with info:
        st.subheader("Live sales")
        st.caption("Updates every 3 seconds, from every device.")
        a, b, c = st.columns(3)
        a.metric("Revenue", f"{sales['total'].sum():g} EGP" if len(sales) else "0 EGP")
        b.metric("Orders", len(sales))
        c.metric("Average order", f"{sales['total'].mean():.1f} EGP" if len(sales) else "0 EGP")
        sold = {}
        for sale in data["sales"]:
            for name, q in sale.get("items", {}).items():
                sold[name] = sold.get(name, 0) + q
        if sold:
            best = max(sold, key=sold.get)
            st.markdown(f"#### {icon(best)} Best seller: {best} ({sold[best]} sold)")
            st.bar_chart(pd.Series(sold, name="Units sold"), color="#F2B632", horizontal=True, height=260)
        else:
            st.info("No sales yet. Scan the code and make the first one.")
    with code:
        st.subheader("Order from your phone")
        st.image(segno.make(SITE_URL, error="m").png_data_uri(scale=8, border=3), width=280)
        st.caption("Point your camera at the code.")
    if len(sales):
        st.subheader("Sales log")
        log = sales[["time", "lines", "total"]].iloc[::-1]
        st.dataframe(log, hide_index=True)
        st.download_button("⬇️ Download log (CSV)", log.to_csv(index=False), "revenue_log.csv")


def inventory_page(data):
    for name, item in data["items"].items():
        if item["stock"] <= LOW_STOCK:
            st.warning(f"⚠️ Low stock: {name} ({item['stock']} left)")
    table = pd.DataFrame([{"Item": k, "Price": v["price"], "Stock": v["stock"]} for k, v in data["items"].items()])
    st.dataframe(
        table, hide_index=True,
        column_config={"Stock": st.column_config.ProgressColumn(
            format="%d", min_value=0, max_value=max(100, int(table["Stock"].max())))},
    )
    left, right = st.columns(2, gap="large")
    with left.form("restock", clear_on_submit=True):
        st.subheader("Restock")
        item = st.selectbox("Item", list(data["items"]))
        qty = st.number_input("Amount", min_value=1, value=10)
        if st.form_submit_button("Restock"):
            restock(item, int(qty))
            st.rerun()
    with right.form("new_item"):
        st.subheader("New item")
        name = st.text_input("Name")
        price = st.text_input("Price")
        stock = st.text_input("Initial stock")
        if st.form_submit_button("Add item"):
            try:
                add_item(name, price, stock)
                st.rerun()
            except ValueError as e:
                st.error(f"Invalid input: {e}")
    with st.form("new_combo"):
        st.subheader("New combo")
        name = st.text_input("Combo name")
        items = st.multiselect("Items (1 of each)", list(data["items"]))
        price = st.text_input("Combo price")
        if st.form_submit_button("Create combo"):
            try:
                add_combo(name, items, price)
                st.rerun()
            except ValueError as e:
                st.error(f"Invalid input: {e}")


# ---------- Start ----------
st.set_page_config(page_title="Concession Stand", page_icon="🍿", layout="wide")
st.markdown(STYLE, unsafe_allow_html=True)
st.markdown(
    "<div class='marquee'><div class='board'><b>CINEMA CONCESSION STAND</b>"
    "<span>NOW SERVING</span></div></div>", unsafe_allow_html=True)
if "cart" not in st.session_state:
    st.session_state.cart = []
shop = load_data()
tab_pos, tab_live, tab_inv = st.tabs(["🧾 POS", "📈 Live", "📦 Inventory"])
with tab_pos:
    pos_page(shop)
with tab_live:
    live_page()
with tab_inv:
    inventory_page(shop)
