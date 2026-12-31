from datetime import datetime
from email.message import EmailMessage
import json
import logging
import os
import re
import smtplib
import sqlite3
import uuid

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'popy_crunch_dev_secret_key_2026')

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configure database (overrideable via DATABASE_PATH for isolated testing or Render disk)
DATABASE = os.environ.get(
    'DATABASE_PATH',
    os.path.join(app.root_path, 'instance', 'popy.db'),
)

EMAIL_REGEX = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
DELIVERY_FEE_STANDARD = 5.00
PROMO_PAIR_DISCOUNT = 1.00

PRODUCTS = [
    {
        'id': 1,
        'name': 'Popy Crunch: Cheese Flavour',
        'short_name': 'Cheese Flavour',
        'flavour': 'Cheese',
        'price': 12.50,
        'description': 'Crispy mini popia coated with a rich and savoury cheese flavour.',
        'tasting_note': 'Rich cheddar dusting over paper-thin fried popia skin.',
        'image': 'cheese-flavour.jpg',
    },
    {
        'id': 2,
        'name': 'Popy Crunch: Salted Egg Flavour',
        'short_name': 'Salted Egg Flavour',
        'flavour': 'Salted Egg',
        'price': 12.50,
        'description': 'Crispy mini popia with a savoury salted egg flavour for a satisfying snack.',
        'tasting_note': 'Golden savoury salted egg glaze with a clean crisp finish.',
        'image': 'salted-egg-flavour.jpg',
    },
]


def get_db():
    db_dir = os.path.dirname(os.path.abspath(DATABASE))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_number TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            address TEXT NOT NULL,
            delivery_method TEXT NOT NULL,
            order_notes TEXT,
            subtotal REAL NOT NULL,
            delivery_fee REAL NOT NULL,
            total REAL NOT NULL,
            order_date TEXT NOT NULL,
            items TEXT NOT NULL
        )
        '''
    )

    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        '''
    )

    conn.commit()
    conn.close()


def get_product_by_id(product_id):
    return next((p for p in PRODUCTS if str(p['id']) == str(product_id)), None)


def build_cart_summary(cart):
    """Single source of truth for cart line items, subtotal, promo discount, and total."""
    cart_items = []
    subtotal = 0.0
    total_quantity = 0

    for product_id, item in cart.items():
        product = get_product_by_id(product_id)
        if not product:
            continue
        qty = max(0, int(item.get('quantity', 0)))
        if qty <= 0:
            continue
        line_total = round(product['price'] * qty, 2)
        subtotal = round(subtotal + line_total, 2)
        total_quantity += qty
        cart_items.append(
            {
                'id': str(product['id']),
                'name': product['name'],
                'short_name': product['short_name'],
                'flavour': product['flavour'],
                'price': product['price'],
                'quantity': qty,
                'image': product['image'],
                'total': line_total,
            }
        )

    promo_discount = round((total_quantity // 2) * PROMO_PAIR_DISCOUNT, 2)
    final_total = round(max(0.0, subtotal - promo_discount), 2)

    return {
        'items': cart_items,
        'subtotal': subtotal,
        'total_quantity': total_quantity,
        'promo_discount': promo_discount,
        'total': final_total,
    }


def send_order_confirmation_email(order):
    """Send an order confirmation email via SMTP when configured in environment variables.

    Non-blocking for checkout reliability: if SMTP credentials are not configured yet
    (e.g. local development before Render env vars are set), returns a clear status
    without failing the order.
    """
    smtp_host = os.environ.get('SMTP_HOST', '').strip()
    smtp_user = os.environ.get('SMTP_USER', '').strip()
    smtp_password = os.environ.get('SMTP_PASSWORD', '').strip()
    smtp_from = os.environ.get('SMTP_FROM', smtp_user).strip()
    owner_email = os.environ.get('OWNER_EMAIL', '').strip()

    try:
        smtp_port = int(os.environ.get('SMTP_PORT', '587'))
    except ValueError:
        smtp_port = 587

    use_tls = os.environ.get('SMTP_USE_TLS', 'true').strip().lower() not in ('0', 'false', 'no')

    if not smtp_host or not smtp_user or not smtp_password:
        logger.info(
            'Order %s saved; SMTP not configured (set SMTP_HOST, SMTP_USER, SMTP_PASSWORD to send emails).',
            order['order_number'],
        )
        return {
            'status': 'not_configured',
            'detail': 'Email receipt is configured for SMTP deployment. Add SMTP_HOST, SMTP_USER, and SMTP_PASSWORD in Render to activate automatic emails.',
        }

    items_plain = '\n'.join(
        f"  - {item['name']} x {item['quantity']} : RM {item['total']:.2f}"
        for item in order['items']
    )
    items_html = ''.join(
        f"<tr><td style='padding:6px 0;border-bottom:1px solid #E7D9C1;'>{item['name']} x {item['quantity']}</td>"
        f"<td style='padding:6px 0;border-bottom:1px solid #E7D9C1;text-align:right;'>RM {item['total']:.2f}</td></tr>"
        for item in order['items']
    )

    delivery_label = 'Delivery' if order['delivery_method'] == 'delivery' else 'Self Pickup'
    promo_line_plain = (
        f"Promo Discount (Buy 2 = RM24): -RM {order['promo_discount']:.2f}\n"
        if order['promo_discount'] > 0
        else ''
    )
    promo_line_html = (
        f"<tr><td style='padding:6px 0;color:#C93B1D;'>Promo Discount (Buy 2 = RM24)</td>"
        f"<td style='padding:6px 0;text-align:right;color:#C93B1D;'>-RM {order['promo_discount']:.2f}</td></tr>"
        if order['promo_discount'] > 0
        else ''
    )

    plain_body = (
        f"Hi {order['customer_name']},\n\n"
        f"Thank you for ordering from Popy Crunch!\n\n"
        f"Order Number: {order['order_number']}\n"
        f"Method: {delivery_label}\n"
        f"Address: {order['address']}\n\n"
        f"Items:\n{items_plain}\n\n"
        f"Subtotal: RM {order['subtotal']:.2f}\n"
        f"{promo_line_plain}"
        f"Delivery Fee: RM {order['delivery_fee']:.2f}\n"
        f"Total Amount: RM {order['total']:.2f}\n\n"
        f"If you have any questions, contact us on WhatsApp at +60 16-236 5868.\n"
        f"Popy Crunch"
    )

    html_body = f"""
    <div style="font-family:Arial,sans-serif;max-width:560px;margin:0 auto;color:#241710;background:#FFFDF7;padding:24px;border:1px solid #E7D9C1;border-radius:12px;">
        <h2 style="margin:0 0 8px;color:#241710;">Order Confirmed: {order['order_number']}</h2>
        <p style="margin:0 0 16px;color:#5C473A;">Hi {order['customer_name']}, thank you for ordering from Popy Crunch.</p>
        <table style="width:100%;border-collapse:collapse;margin-bottom:16px;">
            {items_html}
            <tr><td style="padding:8px 0 4px;">Subtotal</td><td style="padding:8px 0 4px;text-align:right;">RM {order['subtotal']:.2f}</td></tr>
            {promo_line_html}
            <tr><td style="padding:4px 0;">Delivery Fee ({delivery_label})</td><td style="padding:4px 0;text-align:right;">RM {order['delivery_fee']:.2f}</td></tr>
            <tr><td style="padding:10px 0 0;font-weight:bold;border-top:2px solid #F4B41A;">Total Amount</td><td style="padding:10px 0 0;font-weight:bold;text-align:right;border-top:2px solid #F4B41A;">RM {order['total']:.2f}</td></tr>
        </table>
        <p style="margin:0;font-size:13px;color:#5C473A;">Delivery / Pickup details: {order['address']}</p>
    </div>
    """

    msg = EmailMessage()
    msg['Subject'] = f"Popy Crunch Order Confirmation ({order['order_number']})"
    msg['From'] = smtp_from
    msg['To'] = order['email']
    if owner_email:
        msg['Bcc'] = owner_email
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype='html')

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                if use_tls:
                    server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)

        logger.info('Confirmation email sent for order %s to %s', order['order_number'], order['email'])
        return {
            'status': 'sent',
            'detail': f"Order confirmation email sent to {order['email']}.",
        }
    except Exception as exc:
        logger.warning('Failed to send confirmation email for order %s: %s', order['order_number'], exc)
        return {
            'status': 'failed',
            'detail': 'Your order is saved, but we could not send the confirmation email right now. Please save your order number.',
        }


@app.context_processor
def utility_processor():
    def get_cart_count():
        cart = session.get('cart', {})
        return sum(max(0, int(item.get('quantity', 0))) for item in cart.values())

    return dict(get_cart_count=get_cart_count, active_endpoint=request.endpoint)


@app.route('/favicon.ico')
def favicon():
    return send_from_directory(app.static_folder, 'favicon.svg', mimetype='image/svg+xml')


@app.route('/')
def index():
    return render_template('index.html', products=PRODUCTS)


@app.route('/shop')
def shop():
    return render_template('shop.html', products=PRODUCTS)


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/contact', methods=['GET', 'POST'])
def contact():
    errors = {}
    form_data = {'name': '', 'email': '', 'message': ''}
    submitted = False

    if request.method == 'POST':
        form_data['name'] = request.form.get('name', '').strip()
        form_data['email'] = request.form.get('email', '').strip()
        form_data['message'] = request.form.get('message', '').strip()

        if not form_data['name']:
            errors['name'] = 'Please enter your name.'
        if not form_data['email'] or not EMAIL_REGEX.match(form_data['email']):
            errors['email'] = 'Please enter a valid email address.'
        if not form_data['message'] or len(form_data['message']) < 5:
            errors['message'] = 'Please enter a message (at least 5 characters).'

        if not errors:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(
                '''
                INSERT INTO contact_messages (name, email, message, created_at)
                VALUES (?, ?, ?, ?)
                ''',
                (
                    form_data['name'],
                    form_data['email'],
                    form_data['message'],
                    datetime.now().isoformat(),
                ),
            )
            conn.commit()
            conn.close()
            submitted = True
            form_data = {'name': '', 'email': '', 'message': ''}
        else:
            return (
                render_template(
                    'contact.html',
                    errors=errors,
                    form_data=form_data,
                    submitted=False,
                ),
                400,
            )

    return render_template(
        'contact.html',
        errors=errors,
        form_data=form_data,
        submitted=submitted,
    )


@app.route('/cart')
def cart():
    summary = build_cart_summary(session.get('cart', {}))
    return render_template(
        'cart.html',
        cart_items=summary['items'],
        subtotal=summary['subtotal'],
        promo_discount=summary['promo_discount'],
        final_total=summary['total'],
        total_quantity=summary['total_quantity'],
    )


@app.route('/add-to-cart', methods=['POST'])
def add_to_cart():
    payload = request.get_json(silent=True) or {}
    product_id = str(payload.get('product_id', '')).strip()

    try:
        quantity = int(payload.get('quantity', 1))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'message': 'Quantity must be a whole number.'}), 400

    if quantity < 1 or quantity > 99:
        return jsonify({'success': False, 'message': 'Quantity must be between 1 and 99.'}), 400

    product = get_product_by_id(product_id)
    if not product:
        return jsonify({'success': False, 'message': 'Product not found.'}), 404

    cart = session.get('cart', {})
    if product_id in cart:
        new_qty = min(99, int(cart[product_id].get('quantity', 0)) + quantity)
        cart[product_id]['quantity'] = new_qty
    else:
        cart[product_id] = {'quantity': quantity}

    session['cart'] = cart
    session.modified = True

    summary = build_cart_summary(cart)
    return jsonify(
        {
            'success': True,
            'message': f"{product['flavour']} Flavour added to cart.",
            'cart_count': summary['total_quantity'],
            'subtotal': summary['subtotal'],
            'promo_discount': summary['promo_discount'],
            'total': summary['total'],
        }
    )


@app.route('/update-cart', methods=['POST'])
def update_cart():
    payload = request.get_json(silent=True) or {}
    product_id = str(payload.get('product_id', '')).strip()
    action = str(payload.get('action', 'update')).strip()

    try:
        quantity = int(payload.get('quantity', 0))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'message': 'Quantity must be a whole number.'}), 400

    cart = session.get('cart', {})

    if action == 'remove' or quantity <= 0:
        cart.pop(product_id, None)
    elif product_id in cart:
        cart[product_id]['quantity'] = min(99, quantity)
    else:
        return jsonify({'success': False, 'message': 'Item not found in cart.'}), 404

    session['cart'] = cart
    session.modified = True

    summary = build_cart_summary(cart)
    return jsonify(
        {
            'success': True,
            'cart_count': summary['total_quantity'],
            'subtotal': summary['subtotal'],
            'promo_discount': summary['promo_discount'],
            'total': summary['total'],
            'items': summary['items'],
        }
    )


@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    cart = session.get('cart', {})
    summary = build_cart_summary(cart)
    if not summary['items']:
        return redirect(url_for('shop'))

    errors = {}
    form_data = {
        'full_name': '',
        'phone': '',
        'email': '',
        'address': '',
        'delivery_method': 'delivery',
        'order_notes': '',
    }

    if request.method == 'POST':
        form_data['full_name'] = request.form.get('full_name', '').strip()
        form_data['phone'] = request.form.get('phone', '').strip()
        form_data['email'] = request.form.get('email', '').strip()
        form_data['address'] = request.form.get('address', '').strip()
        form_data['delivery_method'] = request.form.get('delivery_method', 'delivery').strip()
        form_data['order_notes'] = request.form.get('order_notes', '').strip()

        if not form_data['full_name']:
            errors['full_name'] = 'Please enter your full name.'
        if not form_data['phone'] or len(re.sub(r'\D', '', form_data['phone'])) < 8:
            errors['phone'] = 'Please enter a valid phone number.'
        if not form_data['email'] or not EMAIL_REGEX.match(form_data['email']):
            errors['email'] = 'Please enter a valid email address for your receipt.'
        if form_data['delivery_method'] not in ('delivery', 'pickup'):
            errors['delivery_method'] = 'Please choose Delivery or Self Pickup.'
        if form_data['delivery_method'] == 'delivery' and not form_data['address']:
            errors['address'] = 'Please enter your delivery address.'

        if errors:
            delivery_fee = (
                DELIVERY_FEE_STANDARD if form_data['delivery_method'] == 'delivery' else 0.0
            )
            return (
                render_template(
                    'checkout.html',
                    cart_items=summary['items'],
                    subtotal=summary['subtotal'],
                    promo_discount=summary['promo_discount'],
                    delivery_fee=delivery_fee,
                    final_total=round(summary['total'] + delivery_fee, 2),
                    errors=errors,
                    form_data=form_data,
                ),
                400,
            )

        delivery_fee = (
            DELIVERY_FEE_STANDARD if form_data['delivery_method'] == 'delivery' else 0.0
        )
        total = round(summary['total'] + delivery_fee, 2)
        stored_address = (
            form_data['address'] if form_data['address'] else 'Self Pickup (arrange via WhatsApp)'
        )
        order_number = f"PC-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            '''
            INSERT INTO orders
            (order_number, customer_name, phone, email, address, delivery_method,
             order_notes, subtotal, delivery_fee, total, order_date, items)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                order_number,
                form_data['full_name'],
                form_data['phone'],
                form_data['email'],
                stored_address,
                form_data['delivery_method'],
                form_data['order_notes'],
                summary['subtotal'],
                delivery_fee,
                total,
                datetime.now().isoformat(),
                json.dumps(summary['items']),
            ),
        )
        conn.commit()
        conn.close()

        order_payload = {
            'order_number': order_number,
            'customer_name': form_data['full_name'],
            'phone': form_data['phone'],
            'email': form_data['email'],
            'address': stored_address,
            'delivery_method': form_data['delivery_method'],
            'order_notes': form_data['order_notes'],
            'items': summary['items'],
            'subtotal': summary['subtotal'],
            'promo_discount': summary['promo_discount'],
            'delivery_fee': delivery_fee,
            'total': total,
        }

        email_result = send_order_confirmation_email(order_payload)
        order_payload['email_status'] = email_result['status']
        order_payload['email_detail'] = email_result['detail']

        session.pop('cart', None)
        session['last_order'] = order_payload
        session.modified = True

        return redirect(url_for('confirmation'))

    delivery_fee = DELIVERY_FEE_STANDARD
    return render_template(
        'checkout.html',
        cart_items=summary['items'],
        subtotal=summary['subtotal'],
        promo_discount=summary['promo_discount'],
        delivery_fee=delivery_fee,
        final_total=round(summary['total'] + delivery_fee, 2),
        errors=errors,
        form_data=form_data,
    )


@app.route('/confirmation')
def confirmation():
    order = session.get('last_order')
    if not order:
        return redirect(url_for('index'))

    # Normalize items to a list so templates can iterate safely using order['items']
    items = order.get('items', [])
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except ValueError:
            items = []
    elif not isinstance(items, list):
        items = []

    order = dict(order)
    order['items'] = items
    return render_template('confirmation.html', order=order)


@app.route('/clear-cart', methods=['POST'])
def clear_cart():
    session.pop('cart', None)
    session.modified = True
    return jsonify({'success': True, 'cart_count': 0})


@app.errorhandler(404)
def page_not_found(_error):
    return render_template('404.html'), 404


with app.app_context():
    init_db()


if __name__ == '__main__':
    port = int(os.environ.get('PORT', '5000'))
    default_host = '0.0.0.0' if 'PORT' in os.environ else '127.0.0.1'
    host = os.environ.get('HOST', default_host)
    debug = os.environ.get('FLASK_DEBUG', '0').lower() in ('1', 'true')
    app.run(debug=debug, host=host, port=port)
