from flask import Flask,render_template,request,redirect,url_for,flash,session,make_response
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
load_dotenv()
import os
from datetime import date, timedelta, datetime
from database import get_users,get_landlords,get_monthly_bills,get_tenants,get_tenants_status,get_properties,get_units,get_payments,insert_users,insert_landlords,insert_units,insert_properties,insert_monthly_bills, check_user_exists, get_monthly_report, get_overdue_tenants_count, get_paid_tenants_count, get_property_report, get_total_collected, get_total_outstanding, get_db, get_landlord_id_by_user, get_units_by_property, get_property_by_id, close_db, get_financials_data, generate_monthly_bills, get_collections_by_property, get_monthly_collections, get_latest_bill_month
from flask_bcrypt import Bcrypt
from functools import wraps

import openpyxl
import secrets
from io import BytesIO
from xhtml2pdf import pisa
from jinja2 import Template
import random


#creating a Flask instance
app = Flask(__name__)

subscription=""


#bcrypt
bcrypt = Bcrypt(app)

app.secret_key = os.getenv('SECRET_KEY')


# decorator function for protected routes
def login_required(f):
    @wraps(f)
    def protected(*args,**kwargs):
        if 'user_id' not in session:
            flash("Please log in first","danger")
            return redirect(url_for('login'))
        return f(*args,**kwargs)
    return protected


# BILL DATES
def get_bill_dates():
    today = date.today()
    bill_month = date(today.year, today.month, 1)
    due_date = date(today.year, today.month, 5) 
    return bill_month, due_date



# http://127.0.0.1:5000/
@app.route('/')
def index():
    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT COUNT(*) FROM properties")
    total_properties = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM tenants WHERE is_active = TRUE")
    total_tenants = cursor.fetchone()[0]
    
    # Sum rent from units that have active tenants
    cursor.execute("""
        SELECT COALESCE(SUM(u.rent_amount), 0) 
        FROM tenants t
        JOIN units u ON t.unit_id = u.id
        WHERE t.is_active = TRUE
    """)
    total_rent = cursor.fetchone()[0]

    cursor.close()
    db.close()

    return render_template('index.html',
        total_properties=total_properties,
        total_tenants=total_tenants,
        total_rent=total_rent
    )



# PROPERTIES
@app.route('/properties')
@login_required
def properties():
    user_id = session.get('user_id')
    landlord_id = get_landlord_id_by_user(user_id)

    if not landlord_id:
        return render_template('properties.html', properties_data=[])

    all_properties = get_properties(landlord_id)
    return render_template('properties.html', properties_data=all_properties)



# ADD PROPERTY
@app.route('/add_property', methods=['POST'])
@login_required
def add_property():
    user_id = session.get('user_id')
    landlord_id = get_landlord_id_by_user(user_id)

    if not landlord_id:
        flash("Error: You are not registered as a landlord.", "danger")
        return redirect(url_for('properties'))
    
    # 1. Property + Bank Details
    property_name = request.form['property_name']
    location = request.form['location']
    bank_name = request.form['bank_name']
    branch = request.form['branch']
    account_name = request.form['account_name']
    account_number = request.form['account_number']

    new_property_id = insert_properties((
        landlord_id, property_name, location, bank_name, branch, account_name, account_number
    ))

    # 2. BULK ADD UNITS - NEW CODE
    bulk_prefix = request.form.get('bulk_prefix')
    bulk_from = request.form.get('bulk_from')
    bulk_to = request.form.get('bulk_to')
    bulk_rent = request.form.get('bulk_rent')
    bulk_maint = request.form.get('bulk_maint')
    bulk_security = request.form.get('bulk_security')
    bulk_garbage = request.form.get('bulk_garbage')

    if bulk_prefix and bulk_from and bulk_to:
        for i in range(int(bulk_from), int(bulk_to) + 1):
            unit_number = f"{i}{bulk_prefix}" # <-- 1A, 2A, 10A format
            insert_units(
                new_property_id, 
                unit_number, 
                float(bulk_rent or 0), 
                float(bulk_maint or 0), 
                float(bulk_security or 0), 
                float(bulk_garbage or 0), 
                False
            )

    # 3. SINGLE UNITS - your existing code
    unit_names = request.form.getlist('unit_name[]')
    unit_rents = request.form.getlist('unit_rent[]')
    maints = request.form.getlist('maintenance_fee[]')
    securities = request.form.getlist('security_fee[]')
    garbages = request.form.getlist('garbage_fee[]')

    for i in range(len(unit_names)):
        name = unit_names[i]
        if name:
            rent = float(unit_rents[i] or 0)
            maint = float(maints[i] or 0)
            security = float(securities[i] or 0)
            garbage = float(garbages[i] or 0)
            insert_units(new_property_id, name, rent, maint, security, garbage, False)

    flash("Property and units created successfully!", "success")
    return redirect(url_for('properties'))



# UNITS
@app.route('/units')
@login_required
def units():
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        landlord_id = session.get('landlord_id')  # NEW: get landlord_id

        if not landlord_id:
            flash("You are not registered as a landlord", 'danger')
            return redirect(url_for('dashboard'))

        # Get all units for this landlord
        cur.execute("""
            SELECT 
                u.id, u.unit_number, u.rent_amount, u.is_occupied,
                p.property_name, p.id as property_id,
                t.tenant_name, t.phone, t.id as tenant_id
            FROM units u
            JOIN properties p ON u.property_id = p.id
            LEFT JOIN tenants t ON u.id = t.unit_id AND t.is_active = TRUE
            WHERE p.landlord_id = %s
            ORDER BY 
            p.property_name,
            CAST(regexp_replace(u.unit_number, '[^0-9]', '', 'g') AS INTEGER),
            regexp_replace(u.unit_number, '[0-9]', '', 'g')
        """, (landlord_id,))  # CHANGED: was session['user_id']
        units = cur.fetchall()

        # Get properties for the "Add Unit" dropdown
        cur.execute("SELECT id, property_name FROM properties WHERE landlord_id = %s ORDER BY property_name", (landlord_id,))  # CHANGED: was session['user_id']
        properties = cur.fetchall()
    db.close()
    return render_template('units.html', units=units, properties=properties)


# ADD UNIT
@app.route('/units/add', methods=['POST'])
@login_required
def add_unit():
    db = get_db()
    with db.cursor() as cur:
        property_id = request.form['property_id']
        unit_number = request.form['unit_number']
        rent_amount = request.form['rent_amount']
        maintenance_fee = request.form.get('maintenance_fee', 0)
        security_fee = request.form.get('security_fee', 0)
        garbage_fee = request.form.get('garbage_fee', 0)
        
        cur.execute("""
            INSERT INTO units 
            (property_id, unit_number, rent_amount, maintenance_fee, security_fee, garbage_fee, is_occupied) 
            VALUES (%s, %s, %s, %s, %s, %s, FALSE)
        """, (property_id, unit_number, rent_amount, maintenance_fee, security_fee, garbage_fee))
        db.commit()
    flash('Unit added successfully', 'success')
    return redirect(url_for('units'))



# VIEW UNITS
@app.route('/units/<int:property_id>')
@login_required
def view_units(property_id):
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        # Get property info
        cur.execute("SELECT * FROM properties WHERE id = %s AND landlord_id = %s", (property_id, session['user_id']))
        property_info = cur.fetchone()

        # Get all units + tenant info + property name
        cur.execute("""
            SELECT 
                u.*, 
                p.property_name,        
                t.id as tenant_id,      
                t.tenant_name          
            FROM units u
            JOIN properties p ON p.id = u.property_id  -- ADDED THIS
            LEFT JOIN tenants t ON t.unit_id = u.id AND t.is_active = TRUE
            WHERE u.property_id = %s
            ORDER BY u.unit_number
        """, (property_id,))
        all_units = cur.fetchall()
    db.close()

    return render_template('units.html', unit_data=all_units, property=property_info)



# TENANTS
@app.route('/tenants')
@login_required
def tenants():
    bill_month, due_date=get_bill_dates()
    generate_monthly_bills(session['user_id'], bill_month, due_date)
    
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        
        # 1. Get all tenants
        cur.execute("""
            SELECT 
                t.id, t.tenant_name, t.email, t.phone,
                p.property_name, 
                u.unit_number, 
                u.rent_amount,
                COALESCE(SUM(pay.amount_paid), 0) as total_paid,
                mb.total_amount as current_bill,
                CASE 
                    WHEN COALESCE(SUM(pay.amount_paid), 0) >= mb.total_amount THEN 'fully_paid'
                    WHEN COALESCE(SUM(pay.amount_paid), 0) > 0 THEN 'partial'
                    ELSE 'unpaid'
                END as status
            FROM tenants t
            JOIN units u ON t.unit_id = u.id
            JOIN properties p ON u.property_id = p.id
            JOIN landlords l ON p.landlord_id = l.id  -- NEW JOIN
            LEFT JOIN monthly_bills mb ON mb.tenant_id = t.id 
                AND mb.bill_month = date_trunc('month', CURRENT_DATE)
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id AND pay.status = 'completed'
            WHERE l.user_id = %s AND t.is_active = true  -- filter by landlord's user_id
            GROUP BY t.id, p.property_name, u.unit_number, u.rent_amount, mb.total_amount
            ORDER BY 
                p.property_name,
                REGEXP_REPLACE(u.unit_number, '[0-9]', '', 'g'),
                CAST(REGEXP_REPLACE(u.unit_number, '[^0-9]', '', 'g') AS INTEGER)    
        """, (session['user_id'],))
        all_tenants = cur.fetchall()

        # 2. Get vacant units for dropdown
        cur.execute("""
            SELECT u.id, u.unit_number, u.rent_amount, u.property_id, p.property_name
            FROM units u 
            JOIN properties p ON p.id = u.property_id
            JOIN landlords l ON p.landlord_id = l.id  -- NEW JOIN
            WHERE l.user_id = %s AND u.is_occupied = FALSE  -- filter by landlord's user_id
            ORDER BY 
                p.property_name,
                REGEXP_REPLACE(u.unit_number, '[0-9]', '', 'g'),
                CAST(REGEXP_REPLACE(u.unit_number, '[^0-9]', '', 'g') AS INTEGER)
        """, (session['user_id'],))
        vacant_units = cur.fetchall()

    return render_template('tenants.html', tenants=all_tenants, units=vacant_units)


# ADD TENANT
@app.route('/add_tenant', methods=['GET', 'POST'])
@login_required
def add_tenant():
    db = get_db()
    try:
        if request.method == 'POST':
            unit_id = request.form.get('unit_id')
            tenant_name = request.form.get('tenant_name')
            email = request.form.get('email')
            phone = request.form.get('phone')
            lease_start_date = request.form.get('lease_start_date')
            lease_end_date = request.form.get('lease_end_date')

            with db.cursor(cursor_factory=RealDictCursor) as cur:
                # 1. Get landlord_id + unit fees
                cur.execute("""
                    SELECT p.landlord_id, u.rent_amount, u.maintenance_fee, u.garbage_fee, u.security_fee 
                    FROM units u 
                    JOIN properties p ON u.property_id = p.id 
                    WHERE u.id = %s
                """, (unit_id,))
                unit_data = cur.fetchone()
                landlord_id = unit_data['landlord_id']

                # 2. Check if user exists
                cur.execute("SELECT id FROM users WHERE email = %s", (email,))
                existing_user = cur.fetchone()
                
                if existing_user:
                    new_user_id = existing_user['id']
                    temp_password = "Use your existing password"
                else:
                    temp_password = "Kodi@1234"
                    hashed = bcrypt.generate_password_hash(temp_password).decode('utf-8')
                    cur.execute("INSERT INTO users(full_name, email, phone, password, role, must_change_password) VALUES(%s,%s,%s,%s,'tenant', TRUE) RETURNING id", (tenant_name, email, phone, hashed))
                    new_user_id = cur.fetchone()['id']

                # 3. Insert tenant - NO DEPOSIT HERE
                cur.execute("""
                    INSERT INTO tenants(user_id, unit_id, lease_start_date, lease_end_date, is_active, tenant_name, email, phone, landlord_id) 
                    VALUES(%s,%s,%s,%s,TRUE,%s,%s,%s,%s) RETURNING id
                """, (new_user_id, unit_id, lease_start_date, lease_end_date, tenant_name, email, phone, landlord_id))
                tenant_id = cur.fetchone()['id'] # tenant_id is ready NOW

                # 4. CREATE FIRST BILL: RENT + FEES ONLY
                bill_month = date.today().replace(day=1)
                due_date = bill_month + timedelta(days=4) # 5th

                rent = unit_data['rent_amount']
                maintenance = unit_data['maintenance_fee'] or 0
                garbage = unit_data['garbage_fee'] or 0
                security = unit_data['security_fee'] or 0
                water = 0
                other = 0
                total = rent + maintenance + garbage + security + water + other

                cur.execute("""
                    INSERT INTO monthly_bills 
                    (tenant_id, bill_month, rent_amount, water_bill, maintenance_fee, security_fee, garbage_fee, other_payments, total_amount, due_date, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'unpaid')
                """, (tenant_id, bill_month, rent, water, maintenance, security, garbage, other, total, due_date))

                # 5. Mark unit as occupied
                cur.execute("UPDATE units SET is_occupied = TRUE WHERE id = %s", (unit_id,))

            db.commit()
            flash(f'Tenant added! First bill: KES {total}.  deposit in Payments page', 'success')
            return redirect(url_for('tenants'))

    except Exception as e:
        db.rollback()
        flash(f'Error: {e}', 'danger')

    # GET request
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT u.id, u.unit_number, u.rent_amount, p.property_name, p.id as property_id 
            FROM units u 
            JOIN properties p ON u.property_id = p.id 
            WHERE p.landlord_id = %s AND u.is_occupied = FALSE
            ORDER BY p.property_name, u.unit_number
        """, (session['user_id'],))
        units = cur.fetchall()
    
    db.close()
    return render_template('tenants.html', units=units)



# VIEW TENANT
@app.route('/tenant/<int:tenant_id>')
@login_required
def view_tenant(tenant_id):
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT t.*, u.unit_number, u.rent_amount, p.property_name, p.landlord_id
            FROM tenants t
            JOIN units u ON t.unit_id = u.id
            JOIN properties p ON u.property_id = p.id
            WHERE t.id = %s
        """, (tenant_id,))
        tenant = cur.fetchone()
    db.close()

    if not tenant:
        flash("Tenant not found")
        return redirect(url_for('units'))
    
    if tenant['landlord_id'] != session.get('landlord_id'):
        flash("You don't have access to this tenant")
        return redirect(url_for('units'))
    
    return render_template('view_tenant.html', tenant=tenant)



# EDIT TENANT
@app.route('/tenant/edit/<int:tenant_id>', methods=['GET', 'POST'])
@login_required
def edit_tenant(tenant_id):
    flash("Edit tenant page coming soon", 'info')
    return redirect(url_for('view_tenant', tenant_id=tenant_id))



# DELETE TENANT
@app.route('/delete_tenant/<int:tenant_id>', methods=['POST'])
@login_required
def delete_tenant(tenant_id):
    if session.get('role') != 'landlord':
        flash("Unauthorized", "danger")
        return redirect(url_for('dashboard'))
        
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur: # <-- CHANGE 1: Add RealDictCursor
        # 1. Get unit_id and user_id before deleting
        cur.execute("SELECT unit_id, user_id FROM tenants WHERE id = %s AND landlord_id = %s", 
                   (tenant_id, session['user_id']))
        tenant = cur.fetchone()
        
        if not tenant:
            flash("Tenant not found", "danger")
            return redirect(url_for('tenants'))
            
        unit_id = tenant['unit_id'] # Now this works
        user_id = tenant['user_id']
        
        # 2. Delete payments FIRST
        cur.execute("DELETE FROM payments WHERE tenant_id = %s", (tenant_id,)) # <-- CHANGE 2
        
        # 3. Delete related bills
        cur.execute("DELETE FROM monthly_bills WHERE tenant_id = %s", (tenant_id,))
        
        # 4. Delete tenant
        cur.execute("DELETE FROM tenants WHERE id = %s", (tenant_id,))
        
        # 5. Free the unit
        cur.execute("UPDATE units SET is_occupied = FALSE WHERE id = %s", (unit_id,))
        
        # 6. Delete user account
        if user_id:
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
        
        db.commit()
        flash("Tenant deleted successfully. Unit is now available.", "success")
    
    return redirect(url_for('tenants'))





# PAYMENT HISTORY
@app.route('/my_payments')
def my_payments():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id'] 
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        # Find all payments for tenants linked to this user_id
        cur.execute("""
            SELECT p.id, p.amount_paid, p.payment_method, p.status, 
                   p.transaction_code, p.paid_at
            FROM payments p
            JOIN tenants t ON p.tenant_id = t.id
            WHERE t.user_id = %s  -- This links user to tenant
            ORDER BY p.paid_at DESC
        """, (user_id,))
        payments = cur.fetchall()

    return render_template('my_payments.html', payments=payments)



# RECORD PAYMENT
@app.route('/record_payment', methods=['GET', 'POST'])
@login_required
def record_payment():
    if session.get('role') != 'landlord':
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))

    landlord_id = session.get('landlord_id')
    db = get_db()

    if request.method == 'POST':
        tenant_id = request.form.get('tenant_id')
        amount = float(request.form.get('amount'))
        payment_method = request.form.get('payment_method')
        transaction_code = request.form.get('transaction_code')
        payment_type = request.form.get('payment_type')
        bill_id = request.form.get('bill_id') if request.form.get('bill_id') else None

        # if no bill then it's a deposit
        if not bill_id:
            payment_type = 'DEPOSIT'
        else:
            payment_type = 'RENT'

        # 1. VALIDATION 
        allowed_types = ['RENT', 'DEPOSIT', 'OTHER_FEE']
        if payment_type not in allowed_types:
            flash("Invalid payment type", 'danger')
            return redirect(url_for('record_payment'))
        
        # Bill is required only for RENT
        if payment_type == 'RENT' and not bill_id:
            flash("Please select a bill for Rent payment", 'warning')
            return redirect(url_for('record_payment'))

        # Force bill_id to None for Deposit/Other
        if payment_type in ['DEPOSIT', 'OTHER_FEE']:
            bill_id = None

        if payment_method == 'Cash' or not transaction_code:
            # Generate unique code: CASH + timestamp
            transaction_code = f"CASH-{datetime.now().strftime('%Y%m%d%H%M%S')}-{random.randint(100,999)}"

        try:
            with db.cursor(cursor_factory=RealDictCursor) as cur:
                # 2. Insert payment
                cur.execute("""
                    INSERT INTO payments(tenant_id, monthly_bills_id, amount_paid, paid_at, payment_method, status, transaction_code, payment_type)
                    VALUES (%s, %s, %s, CURRENT_DATE, %s, 'completed', %s, %s)
                """, (tenant_id, bill_id, amount, payment_method, transaction_code, payment_type))

                # 3. If payment is for a bill, check if bill is now fully paid
                if bill_id:                               
                    cur.execute("SELECT total_amount FROM monthly_bills WHERE id = %s", (bill_id,))
                    total = cur.fetchone()['total_amount']

                    cur.execute("SELECT COALESCE(SUM(amount_paid),0) as paid FROM payments WHERE monthly_bills_id = %s AND status='completed'", (bill_id,))
                    paid = cur.fetchone()['paid']

                    new_status = 'fully_paid' if paid >= total else 'partially_paid'
                    cur.execute("UPDATE monthly_bills SET status = %s WHERE id = %s", (new_status, bill_id))

                db.commit() # Single commit for both insert + update

            flash(f'{payment_type} payment of KES {amount:,.2f} recorded', 'success')
            return redirect(url_for('financials'))
            
        except Exception as e:
            db.rollback()
            flash(f"Error recording payment: {e}", 'danger')
            return redirect(url_for('record_payment'))


    # GET: load tenants + unpaid bills for dropdowns
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT t.id, t.tenant_name, u.unit_number, p.property_name
            FROM tenants t
            JOIN units u ON t.unit_id = u.id
            JOIN properties p ON u.property_id = p.id
            WHERE t.landlord_id = %s AND t.is_active = TRUE
            ORDER BY t.tenant_name
        """, (landlord_id,))
        tenants = cur.fetchall()

        cur.execute("""
            SELECT mb.id, mb.total_amount, mb.bill_month, t.tenant_name, u.unit_number
            FROM monthly_bills mb
            JOIN tenants t ON mb.tenant_id = t.id
            JOIN units u ON t.unit_id = u.id
            JOIN properties p ON u.property_id = p.id
            WHERE p.landlord_id = %s AND mb.status != 'fully_paid'
            ORDER BY mb.bill_month DESC
        """, (landlord_id,))
        bills = cur.fetchall()

    db.close()
    return render_template('record_payment.html', tenants=tenants, bills=bills)



# MARK PAID
@app.route('/mark_paid/<int:bill_id>', methods=['POST'])
@login_required
def mark_paid(bill_id):
    if session.get('role') != 'landlord':
        flash("Unauthorized", "danger")
        return redirect(url_for('dashboard'))
    
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        # 1. Get bill
        cur.execute("SELECT * FROM monthly_bills WHERE id = %s", (bill_id,))
        bill = cur.fetchone()
        if not bill: 
            flash('Bill not found', 'danger')
            return redirect(url_for('bills'))

        # 2. Check how much paid already
        cur.execute("SELECT COALESCE(SUM(amount_paid),0) as paid FROM payments WHERE monthly_bills_id = %s AND status='completed'", (bill_id,))
        paid_so_far = cur.fetchone()['paid']
        balance = bill['total_amount'] - paid_so_far

        if balance <= 0:
            flash('Bill already paid', 'info')
            return redirect(url_for('bills'))

        # 3. Record payment for the balance
        cur.execute("""
            INSERT INTO payments(tenant_id, monthly_bills_id, amount_paid, paid_at, payment_method, status, notes)
            VALUES (%s, %s, %s, CURRENT_DATE, 'Cash', 'completed', 'Marked as Paid')
        """, (bill['tenant_id'], bill_id, balance))

        # 4. Update status
        new_status = 'fully_paid' if paid_so_far + balance >= bill['total_amount'] else 'partially_paid'
        cur.execute("UPDATE monthly_bills SET status = %s WHERE id = %s", (new_status, bill_id))

    db.commit()
    flash(f"Payment of KES {balance:,.2f} recorded. Status: {new_status}", "success")
    return redirect(url_for('bills'))



# UPLOAD WATER READING
@app.route('/upload_water_reading', methods=['POST'])
@login_required
def upload_water_reading():
    unit_id = request.form['unit_id']
    current_reading = float(request.form['current_reading'])
    bill_month = date.fromisoformat(request.form['reading_month']) # <-- read from form now
    
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        # 1. Get rate
        cur.execute("SELECT id, rate_per_unit FROM water_meters WHERE unit_id = %s", (unit_id,))
        meter = cur.fetchone()
        if not meter:
            flash("No water meter found for this unit", "danger")
            return redirect(url_for('units'))
        rate = meter['rate_per_unit'] or 0
        
        # 2. Get last reading
        cur.execute("SELECT current_reading FROM water_readings WHERE unit_id = %s ORDER BY reading_month DESC LIMIT 1", (unit_id,))
        last = cur.fetchone()
        prev_reading = last['current_reading'] if last else 0
        
        units_used = current_reading - prev_reading
        if units_used < 0:
            flash("Current reading cannot be less than previous reading", "danger")
            return redirect(url_for('units'))
        water_amount = units_used * rate
        
        # 3. Insert/Update reading
        cur.execute("""
            INSERT INTO water_readings(unit_id, previous_reading, current_reading, units_used, amount, reading_month) 
            VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (unit_id, reading_month) DO UPDATE SET
                previous_reading = EXCLUDED.previous_reading,
                current_reading = EXCLUDED.current_reading,
                units_used = EXCLUDED.units_used,
                amount = EXCLUDED.amount
        """, (unit_id, prev_reading, current_reading, units_used, water_amount, bill_month))
        
        # 4. Add to monthly_bills
        cur.execute("""
            UPDATE monthly_bills 
            SET water_bill = %s, total_amount = rent_amount + maintenance_fee + security_fee + garbage_fee + %s
            WHERE tenant_id = (SELECT id FROM tenants WHERE unit_id = %s AND is_active = TRUE)
            AND bill_month = %s
        """, (water_amount, water_amount, unit_id, bill_month))
        
    db.commit()
    flash(f"Water reading saved. Used: {units_used} units. Bill: KES {water_amount}", "success")
    return redirect(url_for('units'))



# WATER STATUS
@app.route('/units/water_status')
@login_required
def water_status():
    bill_month = date.today().replace(day=1) # first day of current month
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT 
                p.property_name as property_name,
                u.id,
                u.unit_number,
                COALESCE(wm.rate_per_unit, 0) as rate_per_unit,
                wr.reading_month,
                COALESCE(wr.current_reading, 0) as current_reading,
                COALESCE(wr.units_used, 0) as units_used,
                COALESCE(wr.amount, 0) as water_bill
            FROM units u
            JOIN properties p ON u.property_id = p.id
            LEFT JOIN water_meters wm ON u.id = wm.unit_id
            LEFT JOIN water_readings wr ON u.id = wr.unit_id AND wr.reading_month = %s
            ORDER BY p.property_name, u.unit_number
        """, (bill_month,))
        units = cur.fetchall()

        #bulk modal dropdown
        cur.execute("SELECT id, property_name FROM properties ORDER BY property_name")
        properties = cur.fetchall()
    
        return render_template('water_status.html', units=units, bill_month=bill_month, properties=properties, date=date)


# SAVE WATER READING
@app.route('/save_water_reading', methods=['POST'])
def save_water_reading():
    conn = get_db()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    
    try:
        unit_id = request.form.get('unit_id')
        reading_month = request.form.get('reading_month')
        current_reading = float(request.form.get('current_reading'))
        
        # 1. Get rate
        cur.execute("SELECT rate_per_unit FROM water_meters WHERE unit_id = %s", (unit_id,))
        meter = cur.fetchone()
        rate = float(meter['rate_per_unit']) if meter else 120.0
        
        # 2. Get last reading - ALWAYS define this
        cur.execute("""
            SELECT current_reading FROM water_readings 
            WHERE unit_id = %s ORDER BY reading_month DESC LIMIT 1
        """, (unit_id,))
        last = cur.fetchone()
        previous_reading = float(last['current_reading']) if last else 0.0
        
        # 3. Validate
        if current_reading < previous_reading:
            flash(f'Error: Current reading {current_reading} cannot be less than previous {previous_reading}', 'danger')
            return redirect(url_for('water_status'))
            
        # 4. Calculate only amount
        units_used = current_reading - previous_reading
        amount = units_used * rate
        
        # 5. Insert or Update - DO NOT insert units_used
        cur.execute("""
            INSERT INTO water_readings (unit_id, reading_month, previous_reading, current_reading, amount)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (unit_id, reading_month) DO UPDATE SET
                previous_reading = EXCLUDED.previous_reading,
                current_reading = EXCLUDED.current_reading,
                amount = EXCLUDED.amount
        """, (unit_id, reading_month, previous_reading, current_reading, amount))
        
        conn.commit()
        flash(f'Water reading saved! Units: {units_used}, Bill: KES {amount:,.2f}', 'success')
        
    except Exception as e:
        conn.rollback()
        flash(f'Error saving: {str(e)}', 'danger')
    finally:
        cur.close()
        conn.close()
    
    return redirect(url_for('water_status'))



# ADD WATER_METER  
@app.route('/add_water_meter/<int:unit_id>', methods=['GET', 'POST'])
def add_water_meter(unit_id):
    conn = get_db()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    # Get unit info to show on the form
    cur.execute("SELECT u.unit_number, p.property_name as property_name FROM units u JOIN properties p ON u.property_id = p.id WHERE u.id = %s", (unit_id,))
    unit = cur.fetchone()

    if request.method == 'POST':
        meter_number = request.form.get('meter_number')
        rate = float(request.form.get('rate_per_unit', 120.00))
        initial = float(request.form.get('initial_reading', 0))
        
        try:
            cur.execute("""
                INSERT INTO water_meters (unit_id, meter_number, rate_per_unit, initial_reading)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (unit_id) DO UPDATE SET
                    meter_number = EXCLUDED.meter_number,
                    rate_per_unit = EXCLUDED.rate_per_unit,
                    initial_reading = EXCLUDED.initial_reading
            """, (unit_id, meter_number, rate, initial))
            conn.commit()
            flash(f'Water meter for {unit["unit_number"]} added successfully', 'success')
            return redirect(url_for('water_status'))
        except Exception as e:
            conn.rollback()
            flash(f'Error: {str(e)}', 'danger')
        finally:
            cur.close()
    
    cur.close()
    return render_template('add_water_meter.html', unit=unit)



# BULK METERS
@app.route('/water/bulk-add', methods=['GET', 'POST'])
def bulk_add_water_meters():
    conn = get_db()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    
    if request.method == 'POST':
        property_id = request.form['property_id']
        rate = float(request.form['rate_per_unit'])
        initial = float(request.form['initial_reading'])
        
        # Get all units in that property
        cur.execute("SELECT id FROM units WHERE property_id = %s", (property_id,))
        units = cur.fetchall()
        
        # Insert meter for each unit
        for unit in units:
            cur.execute("""
                INSERT INTO water_meters (unit_id, rate_per_unit, initial_reading) 
                VALUES (%s, %s, %s)
                ON CONFLICT (unit_id) DO UPDATE SET
                    rate_per_unit = EXCLUDED.rate_per_unit,
                    initial_reading = EXCLUDED.initial_reading
            """, (unit['id'], rate, initial))
        
        conn.commit()
        flash(f'{len(units)} meters added for this property!', 'success')
        return redirect(url_for('water_status'))
    
    # GET: Load properties for dropdown
    cur.execute("SELECT id, property_name FROM properties ORDER BY property_name")
    properties = cur.fetchall()
    return render_template('bulk_add_meters.html', properties=properties)



# BULK RATE UPDATE
@app.route('/water/bulk-update-rate', methods=['GET', 'POST'])
@login_required
def bulk_update_water_rate():
    conn = get_db()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    
    if request.method == 'POST':
        property_id = request.form['property_id']
        new_rate = float(request.form['new_rate'])
        
        # Update rate for all meters in this property
        cur.execute("""
            UPDATE water_meters wm
            SET rate_per_unit = %s
            FROM units u 
            WHERE wm.unit_id = u.id AND u.property_id = %s
        """, (new_rate, property_id))
        
        affected = cur.rowcount
        conn.commit()
        flash(f'Rate updated to KES {new_rate} for {affected} meters!', 'success')
        return redirect(url_for('water_status'))
    
    # GET: Load properties
    cur.execute("SELECT id, property_name FROM properties ORDER BY property_name")
    properties = cur.fetchall()
    return render_template('bulk_update_rate.html', properties=properties)



# GENERATE BILLS
@app.route('/bills')
def bills():
    bill_month, due_date=get_bill_dates()
    generate_monthly_bills(session['user_id'], bill_month, due_date)
    if 'landlord_id' not in session:
        return redirect('/login')
    
    landlord_id = session['landlord_id']
    
    latest_month = get_latest_bill_month(landlord_id)
    if not latest_month:
        latest_month = date.today().replace(day=1)

    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT 
                        mb.id,
                        t.tenant_name,
                        u.unit_number,
                        COALESCE(mb.rent_amount, mb.total_amount) as rent_amount,
                        COALESCE(mb.water_bill, 0) as water_bill,
                        COALESCE(mb.maintenance_fee, 0) as maintenance_fee,
                        COALESCE(mb.security_fee, 0) as security_fee,
                        COALESCE(mb.garbage_fee, 0) as garbage_fee,
                        COALESCE(mb.other_payments, 0) as other_payments,
                        COALESCE(mb.deposit_to_add, 0) as deposit_to_add,
                        -- Recalculate total from parts
                        COALESCE(mb.rent_amount,0)+COALESCE(mb.water_bill,0)+COALESCE(mb.maintenance_fee,0)+COALESCE(mb.security_fee,0)+COALESCE(mb.garbage_fee,0)+COALESCE(mb.other_payments,0)+COALESCE(mb.deposit_to_add,0) as total_amount,
        
                        COALESCE(SUM(pay.amount_paid), 0) as paid_amount,  -- ADD THIS
                        COALESCE(mb.total_amount,0) - COALESCE(SUM(pay.amount_paid), 0) as balance, -- ADD THIS
        
                        mb.due_date,
                        CASE 
                            WHEN COALESCE(SUM(pay.amount_paid), 0) >= mb.total_amount THEN 'paid'
                            WHEN mb.due_date < CURRENT_DATE AND COALESCE(SUM(pay.amount_paid), 0) < mb.total_amount THEN 'overdue'
                            ELSE 'unpaid' 
                        END as status
                    FROM monthly_bills mb
                    JOIN tenants t ON t.id = mb.tenant_id
                    JOIN units u ON u.id = t.unit_id
                    LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id AND pay.status = 'completed'
                    WHERE t.landlord_id = %s AND mb.bill_month = %s
                    GROUP BY mb.id, t.tenant_name, u.unit_number, mb.rent_amount, mb.water_bill, 
                            mb.maintenance_fee, mb.security_fee, mb.garbage_fee, mb.other_payments, 
                            mb.deposit_to_add, mb.total_amount, mb.due_date
                    ORDER BY mb.due_date ASC
                """, (landlord_id, latest_month))              
                bills_data = cur.fetchall()

    return render_template('bills.html', bills=bills_data, current_month=latest_month)



# FINANCIALS
@app.route('/financials')
@login_required
def financials():
    bill_month, due_date=get_bill_dates()
    generate_monthly_bills(session['user_id'], bill_month, due_date)

    if session.get('role') != 'landlord':
        flash("Access denied", "danger")
        return redirect(url_for('dashboard'))
    
    landlord_id = session.get('landlord_id')
    filter_type = request.args.get('filter', 'all') # all, rent, deposit

    payments_data = get_financials_data(landlord_id, filter_type) # pass filter down
    
    # Get summary totals - FIXED to include deposits
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            -- 1. This Month Collected: from ALL payments
            SELECT
                (SELECT COALESCE(SUM(p.amount_paid), 0) 
                FROM payments p
                JOIN tenants t2 ON p.tenant_id = t2.id  -- JOIN tenants here
                WHERE t2.landlord_id = %s AND p.status='completed' 
                AND DATE_TRUNC('month', p.paid_at) = DATE_TRUNC('month', CURRENT_DATE)) as this_month,

                -- 2. Total Outstanding: from bills only
                COALESCE(SUM(mb.total_amount - COALESCE(pay_sum.paid, 0)), 0) as outstanding,

                -- 3. Total Billed this month: from bills only
                COALESCE(SUM(CASE WHEN mb.bill_month = DATE_TRUNC('month', CURRENT_DATE) THEN mb.total_amount ELSE 0 END), 0) as total_billed
            FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            JOIN units u ON u.id = t.unit_id
            LEFT JOIN (
                SELECT monthly_bills_id, SUM(amount_paid) as paid 
                FROM payments WHERE status='completed' GROUP BY monthly_bills_id
            ) pay_sum ON pay_sum.monthly_bills_id = mb.id
            WHERE t.landlord_id = %s  -- Changed from prop.landlord_id
        """, (landlord_id, landlord_id))
        summary = cur.fetchone()
    return render_template('financials.html', payments_data=payments_data, summary=summary, filter_type=filter_type)



# PDFs & EXCEL
@app.route('/financials/export/excel')
@login_required
def export_financials_excel():
    landlord_id = session.get('landlord_id')
    payments_data = get_financials_data(landlord_id)
    
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Financials"
    
    headers = ['Tenant ID', 'Tenant Name', 'Property/Unit', 'Bill Amount', 'Paid Amount', 'Balance', 'Due Date', 'Status']
    ws.append(headers)
    
    for p in payments_data:
        ws.append([
            p['tenant_id'], p['tenant_name'], p['prop_unit'], 
            p['total_amount'], p['amount_paid'], p['balance'],
            p['due_date'].strftime('%d-%b-%Y') if p['due_date'] else '', p['status']
        ])
    
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    response.headers['Content-Disposition'] = 'attachment; filename=Financials.xlsx'
    return response



# PDF
@app.route('/financials/export/pdf')
@login_required
def export_financials_pdf():
    landlord_id = session.get('landlord_id')
    payments_data = get_financials_data(landlord_id)
    
    rendered = render_template('financials_pdf.html', payments_data=payments_data, date=datetime.now().strftime('%d %b %Y'))
    
    result = BytesIO()
    pisa.CreatePDF(rendered, dest=result)
    result.seek(0)
    
    response = make_response(result.getvalue())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=Financials.pdf'
    return response



## REPORTS
@app.route('/reports')
@login_required
def reports():
    bill_month, due_date = get_bill_dates()
    generate_monthly_bills(session['user_id'], bill_month, due_date)

    landlord_id = session['landlord_id']
    monthly = get_monthly_collections(landlord_id) or []
    
    return render_template('reports.html',
                           total_collected=get_total_collected(landlord_id) or 0,
                           total_outstanding=get_total_outstanding(landlord_id)  or 0,
                           paid_count=get_paid_tenants_count(landlord_id) or 0,
                           overdue_count=get_overdue_tenants_count(landlord_id) or 0,
                           monthly_data=monthly,  # for table: newest first
                           monthly_data_chart=list(reversed(monthly)), # for chart: oldest first
                           property_data=get_collections_by_property(landlord_id) or [],
                           )


# OUR FEATURES
@app.route('/features')
def features():
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        # 1. Get properties
        cur.execute("""
            SELECT p.id, p.property_name, p.location, COUNT(u.id) as total_units
            FROM properties p
            LEFT JOIN units u ON u.property_id = p.id
            GROUP BY p.id, p.property_name, p.location
        """)
        properties = cur.fetchall()

        # 2. Get vacant units 
        cur.execute("""
            SELECT u.id, u.unit_number, u.rent_amount, 
                   p.property_name, p.location 
            FROM units u
            JOIN properties p ON p.id = u.property_id
            WHERE u.is_occupied = FALSE
        """)
        units = cur.fetchall()
    
    return render_template('features.html', properties=properties, units=units)



## SUPPORT
@app.route('/support', methods=['GET', 'POST'])
def support():
    if request.method == 'POST':
        # Support form submissions to be processed here later
        pass
    return render_template('support.html')



# PRICING
@app.route('/pricing')
def pricing():
    return render_template('pricing.html')



## ENTERPRISE PLAN
@app.route('/contact', methods=['GET', 'POST'])
def enterprise_submit():
    if request.method == 'POST':
        name = request.form['name']
        company = request.form['company']
        email = request.form['email']
        phone = request.form['phone']
        units = request.form['units']
        needs = request.form.getlist('needs') # gets all checked boxes
        
        # 1. Save to DB
        # 2. Send email to you
        # 3. Send auto-reply to client
        
        flash('Thanks! Our enterprise team will contact you within 24 hours.', 'success')
        return redirect(url_for('contact'))
    
    return render_template('contact.html')



# DASHBOARD
@app.route('/dashboard')
@login_required
def dashboard():
    bill_month, due_date=get_bill_dates()

    user_id = session.get('user_id')
    role = session.get('role')
    
    if not user_id:
        return redirect(url_for('login'))

    if role == 'landlord':
        landlord_id = session.get('landlord_id')

        msg = generate_monthly_bills(landlord_id, bill_month, due_date)

        return render_template('dashboard.html', # landlord dashboard
                           total_collected=get_total_collected(landlord_id),
                           total_outstanding=get_total_outstanding(landlord_id),
                           paid_count=get_paid_tenants_count(landlord_id),
                           tenants=get_tenants_status(landlord_id),
                           overdue_count=get_overdue_tenants_count(landlord_id))
    
    elif role == 'tenant':
        db = get_db()
        with db.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    t.id,
                    t.tenant_name,
                    COALESCE(t.balance, 0) as balance,
                    t.lease_start_date,
                    t.lease_end_date,
                    COALESCE(u.unit_number, 'N/A') as unit_number,
                    COALESCE(p.property_name, 'Not Assigned') as property_name,
                    COALESCE(u.rent_amount, 0) as rent_amount  -- GET IT FROM UNITS
                FROM tenants t
                LEFT JOIN units u ON t.unit_id = u.id
                LEFT JOIN properties p ON u.property_id = p.id
                WHERE t.user_id = %s
            """, (user_id,))
            tenant = cur.fetchone()
    
        if not tenant:
            flash("No tenant record found. Contact your landlord.",'danger')
            return redirect(url_for('logout'))
    
        return render_template('tenant_dashboard.html', tenant=tenant) # tenant dashboard 
    
    else:
        return redirect(url_for('login'))



# LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = check_user_exists(email)
        
        if not user:
            flash("User doesn't exist, please register",'danger')
            return redirect(url_for('register'))
            
        elif bcrypt.check_password_hash(user['password'], password):
            session['email'] = user['email']
            session['user_id'] = user['id']
            session['role'] = user['role']


            if user.get('must_change_password'):
                flash("Please change your temporary password",'warning')
                return redirect(url_for('change_password'))
            

            # getting landlord_id if user is a landlord
            if user['role'] == 'landlord':
                db = get_db()
                with db.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("SELECT id FROM landlords WHERE user_id = %s", (user['id'],))
                    landlord = cur.fetchone()
                    if landlord:
                        session['landlord_id'] = landlord['id']
                    else:
                        session['landlord_id'] = None
                        flash("Your landlord profile is missing. Contact admin.",'warning')
            else:
                session['landlord_id'] = None # for tenants

            flash("Login successful",'success')
            return redirect(url_for('dashboard')) 
            
        else:
            flash("Password incorrect",'danger')
            return redirect(url_for('login'))
            
    return render_template('login.html') 



# CHANGE PASSWORD
@app.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        new_password = request.form['new_password']
        confirm = request.form['confirm_password']
        
        if new_password != confirm:
            flash("Passwords do not match", 'danger')
            return redirect(url_for('change_password'))
            
        db = get_db()
        with db.cursor() as cur:
            hashed = bcrypt.generate_password_hash(new_password).decode('utf-8') 
            cur.execute("""
                UPDATE users 
                SET password = %s, must_change_password = FALSE 
                WHERE id = %s
            """, (hashed, session['user_id']))
            db.commit()
        
        flash("Password changed successfully!", 'success')
        return redirect(url_for('dashboard'))
        
    return render_template('change_password.html')



# REGISTER

@app.route('/register', methods=['GET','POST'])
def register():
    
    sub = request.args.get("sub", "starter")  # Returns "starter"
    subscription=sub

    if request.method == 'POST':
        full_name = request.form['full_name']
        email = request.form['email']
        phone_number = request.form['phone_number']
        role = request.form.get('role', 'landlord')
        password = request.form['password']
        
        print("subscription", subscription)
        

        if check_user_exists(email):
            flash("User already exists",'danger')
            return redirect(url_for('register'))
        
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

        # 1. Create the user first
        user_id = insert_users((full_name, email, phone_number, role, hashed_password))

        db = get_db()
        with db.cursor() as cur:
            # 2. IF tenant: Link to existing tenant record
            if role == 'tenant':
                cur.execute("SELECT id FROM tenants WHERE email = %s AND user_id IS NULL LIMIT 1", (email,))
                tenant_record = cur.fetchone()

                if tenant_record:
                    cur.execute("UPDATE tenants SET user_id = %s WHERE id = %s", (user_id, tenant_record['id']))
                    flash("Account linked! You now have access to your tenant portal.",'success')
                else:
                    flash("Account created successfully. Browse vacancies or wait for your landlord to add you.",'info')
            
            # 3. IF landlord: Create landlord profile.
            else: # role == 'landlord'
                cur.execute("""
                    INSERT INTO landlords (user_id) 
                    VALUES (%s) RETURNING id
                """, (user_id,))
                landlord_id = cur.fetchone()[0]
                session['landlord_id'] = landlord_id 
                flash("Landlord account created successfully. Please log in.",'success') 
            
            db.commit()
        
        return redirect(url_for('login'))
    
    print("subscription ", subscription)

    return render_template('register.html', subscription=subscription)



# LOGOUT
@app.route('/logout')
def logout():
    session.clear() 
    flash("Logged out successfully",'success')
    return redirect(url_for('login'))

app.teardown_appcontext(close_db)

if __name__ == '__main__':
    app.run(debug=True)










