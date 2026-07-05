from flask import Flask,render_template,request,redirect,url_for,flash,session
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
load_dotenv()
import os
from datetime import date, timedelta
from database import get_users,get_landlords,get_monthly_bills,get_tenants,get_tenants_status,get_properties,get_units,get_payments,insert_users,insert_landlords,insert_tenants,insert_units,insert_properties,insert_payments,insert_monthly_bills, check_user_exists, get_monthly_report, get_overdue_tenants_count, get_paid_tenants_count, get_property_report, get_total_collected, get_total_outstanding, get_db
from flask_bcrypt import Bcrypt
from functools import wraps


#creating a Flask instance
app = Flask(__name__)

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


# http://127.0.0.1:5000/
@app.route('/') 
def index(): #view function
    return render_template('index.html')


@app.route('/properties')
@login_required
def properties():
    all_properties = get_properties(session['user_id'])
    return render_template('properties.html', properties_data=all_properties)


@app.route('/add_property', methods=['POST'])
@login_required
def add_property():
        landlord_id = session['user_id']
        property_name = request.form['property_name']
        location = request.form['location']
        new_property_id = insert_properties((landlord_id, property_name, location))

        unit_names = request.form.getlist('unit_name[]')
        unit_rents = request.form.getlist('unit_rent[]')
        for name, rent in zip(unit_names, unit_rents):
            if name and rent:
                insert_units(new_property_id, name, float(rent), False)

        flash("Property and units created successfully!", "success")
        return redirect(url_for('properties'))


@app.route('/units/<int:property_id>')
@login_required
def units(property_id):
    all_units = get_units(property_id)
    property_info = next((p for p in get_properties(session['user_id']) if p['id']==property_id), None)
    return render_template('units.html', unit_data=all_units, property=property_info)


@app.route('/add_unit',methods=['POST'])
@login_required
def add_unit():
    property_id = request.form['property_id']
    unit_number = request.form['unit_number']
    rent_amount = request.form['monthly_rent']
    insert_units(property_id, unit_number, rent_amount, False)

    flash("Unit added successfully",'success')
    return redirect(url_for('units', property_id=property_id))

@app.route('/tenants')
@login_required
def tenants():
    all_tenants = get_tenants_status(session['user_id'])
    # Get vacant units for dropdown
    conn = get_db()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT u.id, u.unit_number, u.rent_amount, u.property_id, p.property_name 
            FROM units u JOIN properties p ON p.id = u.property_id 
            WHERE p.landlord_id = %s AND u.is_occupied = FALSE
        """, (session['user_id'],))
        vacant_units = cur.fetchall()
    return render_template('tenants.html', tenants=all_tenants, units=vacant_units)


@app.route('/add_tenant', methods=['POST'])
@login_required
def add_tenant():
    unit_id = int(request.form['unit_id'])
    tenant_name = request.form['full_name']
    email = request.form['email']
    phone = request.form['phone']
    deposit = float(request.form.get('deposit_amount', 0))

    conn = get_db()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:

    # 1. Check if this email already has a Tenant record for this landlord
        cur.execute("SELECT id FROM tenants WHERE email = %s AND landlord_id = %s", (email, session['user_id']))
        if cur.fetchone():
            flash("This tenant email already exists for your properties", 'warning')
            return redirect(url_for('tenants'))

    # 2. Create Tenant record with NO user_id yet
    lease_start = date.today()
    lease_end = date.today() + timedelta(days=365)
    insert_tenants((None, unit_id, lease_start, lease_end, deposit, True, tenant_name, email, phone)) # user_id = NULL

    # 3. Mark unit as occupied
    cur.execute("UPDATE units SET is_occupied = TRUE WHERE id = %s", (unit_id,))

    # 4. Auto-create current month bill
    cur.execute("SELECT rent_amount FROM units WHERE id = %s", (unit_id,))
    rent = float(cur.fetchone()['rent_amount'])
    tenant_id = cur.fetchone()[0] # or use RETURNING id in insert_tenants
    bill_month = date.today().replace(day=1)
    due_date = bill_month + timedelta(days=5)
    insert_monthly_bills((tenant_id, bill_month, rent, 0, 0, 0, 0, due_date, 'pending'))

    flash(f"Tenant {tenant_name} added. They can register later to access their portal.", 'success')
    return redirect(url_for('tenants'))


@app.route('/financials')
@login_required
def financials():
    return render_template('financials.html', payment_data=get_payments())


@app.route('/reports')
@login_required
def reports():
    return render_template('reports.html',
                           total_collected=get_total_collected(),
                           total_outstanding=get_total_outstanding(),
                           paid_count=get_paid_tenants_count(),
                           overdue_count=get_overdue_tenants_count(),
                           monthly_report=get_monthly_report(),
                           property_report=get_property_report())

   
@app.route('/dashboard')
@login_required
def dashboard():
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/login')
    return render_template('dashboard.html',
                           total_collected=get_total_collected(),
                           total_outstanding=get_total_outstanding(),
                           paid_count=get_paid_tenants_count(),
                           tenants=get_tenants_status(user_id),
                           overdue_count=get_overdue_tenants_count())


# OUR FEATURES
@app.route('/features')
def features():
    conn = get_db()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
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


# SUPPORT
@app.route('/support', methods=['GET', 'POST'])
def support():
    if request.method == 'POST':
        # You can process your support form submissions here later
        pass
    return render_template('support.html')

# PRICING
@app.route('/pricing')
def pricing():
    return render_template('pricing.html')


#LOGIN
@app.route('/login',methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = check_user_exists(email)
        if not user:
            flash("User doesn't exist, please register",'danger')
        elif bcrypt.check_password_hash(user['password'], password):
            session['email'] = user['email']
            session['user_id'] = user['id']
            session['role'] = user['role']

            flash("Login successful",'success')
            return redirect(url_for('dashboard'))
        else:
            flash("Password incorrect",'danger')
    return render_template('login.html')


#REGISTER
@app.route('/register',methods=['GET','POST'])
def register():
    if request.method == 'POST':
        full_name = request.form['full_name']
        email = request.form['email']
        phone_number = request.form['phone_number']
        role = request.form.get('role', 'landlord')
        password = request.form['password']

        if check_user_exists(email):
            flash("User already exists",'danger')
        else:
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

            # 1. Create the user first
            user_id = insert_users((full_name, email, phone_number, role, hashed_password))

            # 2. IF tenant: Check if landlord already added this email
            if role == 'tenant':
                cur = get_db().cursor()
                # Look for a tenant record with this email that has no user_id yet
                cur.execute("SELECT id FROM tenants WHERE email = %s AND user_id IS NULL LIMIT 1", (email,))
                tenant_record = cur.fetchone()

                if tenant_record:
                    # Link them: update tenants.user_id = new user.id
                    cur.execute("UPDATE tenants SET user_id = %s WHERE id = %s", (user_id, tenant_record['id']))
                    get_db().commit()
                    flash("Account linked! You now have access to your tenant portal.",'success')
                else:
                    # No pre-added tenant found. They're just browsing vacancies.
                    flash("Account created successfully. Browse vacancies or wait for your landlord to add you.",'info')
            else:
                # role == landlord
                flash("Account created successfully. Please log in.",'success')

            return redirect(url_for('login'))
    return render_template('register.html')


#LOGOUT
@app.route('/logout')
def logout():
    session.clear() 
    flash("Logged out successfully",'success')
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)










