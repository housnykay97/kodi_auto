import psycopg2
import os
import json

from psycopg2.extras import RealDictCursor
from datetime import date, timedelta
from calendar import monthrange
from dotenv import load_dotenv
from flask import g
load_dotenv()

# establish connection to Postgres
def get_db():
    # Create connection only if it doesn't exist for this request
    if 'db' not in g:
        g.db = psycopg2.connect(host='localhost',port='5432',user='postgres',password='Hussna15#',dbname='kodiauto')
    return g.db

def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


ALLOWED_TABLES = {'users', 'landlords', 'tenants', 'properties', 'units', 'payments', 'monthly_bills', 'water_meters', 'water_readings'}

# ============ FETCH ============
def get_users():
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select * from users order by id desc")
        return cur.fetchall()


def get_landlords():
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select l.*, u.full_name, u.email from landlords l join users u on u.id = l.user_id")
        return cur.fetchall()


def get_landlord_id_by_user(user_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT id FROM landlords WHERE user_id = %s", (user_id,))
        result = cur.fetchone()
        return result['id'] if result else None


def get_tenants():
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select t.*, u.full_name, u.email, u.phone from tenants t join users u on u.id = t.user_id")
        return cur.fetchall()
    

def get_properties(landlord_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('select id, property_name, location from properties where landlord_id = %s order by id desc', (landlord_id,))
        rows = cur.fetchall()
        return rows
    

def get_property_by_id(property_id):
    """Get single property details by ID"""
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT * FROM properties WHERE id = %s", (property_id,))
        property = cur.fetchone()
    return property    
    

def get_units(property_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('select * from units where property_id = %s order by id', (int(property_id),))
        return cur.fetchall()
    
    
def get_units_by_property(property_id):
    conn = get_db()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT u.id, u.unit_number, u.rent_amount, u.property_id, u.is_occupied,
                   t.tenant_name, t.phone
            FROM units u
            LEFT JOIN tenants t ON u.id = t.unit_id AND t.is_active = true
            WHERE u.property_id = %s
            ORDER BY u.id
        """, (property_id,))
        return cur.fetchall()



def get_payments():
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT
                t.id as tenant_id,
                t.tenant_name,
                prop.property_name || ' / ' || u.unit_number as prop_unit,
                mb.total_amount,
                pay.amount_paid,
                pay.payment_method,
                pay.notes,
                pay.paid_at,
                mb.total_amount - COALESCE(SUM(pay2.amount_paid) OVER (PARTITION BY mb.id), 0) as balance,
                pay.paid_at as due_date,
                mb.status
            FROM payments pay
            LEFT JOIN monthly_bills mb ON mb.id = pay.monthly_bills_id
            JOIN tenants t ON t.id = pay.tenant_id
            JOIN units u ON u.id = t.unit_id
            JOIN properties prop ON prop.id = u.property_id
            ORDER BY pay.paid_at DESC
        """)
        return cur.fetchall()


def get_monthly_bills(landlord_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT mb.id, mb.tenant_id, mb.unit_id, mb.bill_month, mb.total_amount,
                   mb.water_bill, mb.maintenance_fee, mb.security_fee, mb.garbage_fee,
                   mb.rent_amount, mb.other_payments, mb.deposit_to_add, mb.notes,
                   mb.status, mb.due_date, mb.created_at,
                   t.tenant_name,
                   u.full_name as user_name,
                   un.unit_number,
                   COALESCE(SUM(p.amount_paid), 0) as paid_amount,
                   mb.total_amount - COALESCE(SUM(p.amount_paid), 0) as balance
            FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            JOIN users u ON u.id = t.user_id
            JOIN units un ON un.id = mb.unit_id
            LEFT JOIN payments p ON p.monthly_bills_id = mb.id AND p.status = 'completed'
            WHERE t.landlord_id = %s  -- MUST use t.
            GROUP BY mb.id, t.tenant_name, u.full_name, un.unit_number
            ORDER BY mb.bill_month DESC
        """, (landlord_id,))
        return cur.fetchall()
    




# GET DATA (REUSABLE)
def get_data(table):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        if table not in ALLOWED_TABLES:
            raise ValueError("Invalid table name")
        cur.execute(f"select * from {table}")
        return cur.fetchall()
  
    

# ============ INSERT ============
def insert_users(user_tuple):
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
    # user_tuple = (full_name, email, phone, role, password_hash)
        cur.execute("insert into users(full_name,email,phone,role,password) values(%s,%s,%s,%s,%s) RETURNING id", user_tuple)
        new_id = cur.fetchone()['id']
        db.commit()
        return new_id


def insert_landlords(user_id, bank_details_dict):
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        bank_details_json = json.dumps(bank_details_dict)
        cur.execute("insert into landlords(user_id,bank_details) values(%s,%s)", (user_id, bank_details_json))
        db.commit()


def insert_properties(property_data):
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        # (landlord_id, property_name, location, bank_name, branch, account_name, account_number)
        cur.execute("""
            INSERT INTO properties(landlord_id, property_name, location, bank_name, branch, account_name, account_number) 
            VALUES (%s,%s,%s,%s,%s,%s,%s) 
            RETURNING id
        """, property_data)
        new_id = cur.fetchone()['id']
        db.commit()
        return new_id
    

def insert_units(property_id, unit_number, rent, maint, security, garbage, is_occupied):
    # data = (property_id, unit_number, rent_amount, maintenance_fee, security_fee, garbage_fee, is_occupied)
    db = get_db()
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            INSERT INTO units (property_id, unit_number, rent_amount, maintenance_fee, security_fee, garbage_fee, is_occupied) 
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (property_id, unit_number, rent, maint, security, garbage, is_occupied))
        db.commit()



def insert_monthly_bills(monthly_tuple):
    db = get_db()
    monthly_tuple = list(monthly_tuple)
    
    # monthly_tuple = (tenant_id, bill_month, total_amount, water_bill, maintenance_fee, security_fee, other_payments, due_date, status)
    
    # if due_date is None, set to 5th of bill_month
    if monthly_tuple[7] is None:
        bill_month = monthly_tuple[1]
        monthly_tuple[7] = bill_month.replace(day=5)
    
    with db.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            INSERT INTO monthly_bills
            (tenant_id,bill_month,total_amount,water_bill,maintenance_fee,security_fee,other_payments,due_date,status) 
            VALUES(%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, tuple(monthly_tuple))
        db.commit()        






# ============ CHECKS / REPORTS ============
def check_user_exists(email):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select * from users where email = %s", (email,))
        return cur.fetchone()



def get_monthly_report(landlord_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT
                TO_CHAR(mb.bill_month, 'YYYY-MM') as month,
                SUM(mb.total_amount) as expected,
                COALESCE(SUM(pay.amount_paid), 0) as collected,
                SUM(mb.total_amount) - COALESCE(SUM(pay.amount_paid), 0) as balance
            FROM monthly_bills mb
            JOIN tenants t ON mb.tenant_id = t.id
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id AND pay.status = 'completed'
            WHERE t.landlord_id = %s  -- THIS WAS MISSING
            GROUP BY TO_CHAR(mb.bill_month, 'YYYY-MM')
            ORDER BY month DESC LIMIT 12
        """, (landlord_id,))
        return cur.fetchall()



def get_property_report(landlord_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT
                prop.property_name,
                COUNT(u.id) as units,
                SUM(u.rent_amount) as expected_monthly,
                COALESCE(SUM(pay.amount_paid), 0) as collected,
                SUM(u.rent_amount) - COALESCE(SUM(pay.amount_paid), 0) as outstanding
            FROM properties prop
            JOIN units u ON u.property_id = prop.id
            LEFT JOIN tenants t ON t.unit_id = u.id AND t.is_active = TRUE
            LEFT JOIN monthly_bills mb ON mb.tenant_id = t.id AND mb.bill_month = DATE_TRUNC('month', CURRENT_DATE)
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id AND pay.status = 'completed'
            WHERE prop.landlord_id = %s  -- THIS WAS MISSING
            GROUP BY prop.id, prop.property_name
            ORDER BY prop.property_name
        """, (landlord_id,))
        return cur.fetchall()
    


def get_tenants_status(landlord_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT 
                t.id,
                t.tenant_name,
                t.email,
                t.phone,
                u.unit_number,
                prop.property_name,
                mb.due_date,  
                mb.total_amount,
                u.rent_amount,
                COALESCE(SUM(pay.amount_paid), 0) AS total_paid,
                (mb.total_amount - COALESCE(SUM(pay.amount_paid), 0)) AS balance,
                CASE 
                    WHEN COALESCE(SUM(pay.amount_paid), 0) >= mb.total_amount THEN 'fully_paid'
                    WHEN COALESCE(SUM(pay.amount_paid), 0) > 0 THEN 'partial'
                    ELSE 'unpaid' 
                END AS status
            FROM tenants t
            JOIN units u ON u.id = t.unit_id
            JOIN properties prop ON prop.id = u.property_id
            LEFT JOIN monthly_bills mb ON mb.tenant_id = t.id 
                AND mb.bill_month = DATE_TRUNC('month', CURRENT_DATE)
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id AND pay.status = 'completed'
            WHERE prop.landlord_id = %s 
              AND t.is_active = TRUE
              AND mb.id IS NOT NULL -- only tenants with a bill this month
            GROUP BY t.id, t.tenant_name, t.email, t.phone, u.unit_number, prop.property_name, u.rent_amount, mb.id, mb.total_amount, mb.due_date
            HAVING (mb.total_amount - COALESCE(SUM(pay.amount_paid), 0)) > 0 -- cleaner: show only balance > 0
            ORDER BY balance DESC, mb.due_date ASC
            LIMIT 5
        """, (landlord_id,))
        return cur.fetchall()



def get_latest_bill_month(landlord_id):
    with get_db().cursor() as cur:
        cur.execute("""
            SELECT MAX(mb.bill_month) 
            FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            WHERE t.landlord_id = %s
        """, (landlord_id,))
        row = cur.fetchone()
        return row[0] if row and row[0] else None
    





def get_total_collected(landlord_id):
    latest_month = get_latest_bill_month(landlord_id)
    if not latest_month: return 0
    with get_db().cursor() as cur:
        cur.execute("""
            SELECT COALESCE(SUM(p.amount_paid), 0)
            FROM payments p
            JOIN tenants t ON p.tenant_id = t.id
            WHERE t.landlord_id = %s AND p.status = 'completed'
            AND p.paid_at >= %s AND p.paid_at < %s + interval '1 month'
        """, (landlord_id, latest_month, latest_month))
        row = cur.fetchone()
        return row[0] if row else 0



def get_total_outstanding(landlord_id):
    latest_month = get_latest_bill_month(landlord_id)
    if not latest_month: return 0
    with get_db().cursor() as cur:
        cur.execute("""
            SELECT COALESCE(SUM(mb.total_amount), 0) - COALESCE(SUM(p.amount_paid), 0)
            FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            LEFT JOIN payments p ON p.monthly_bills_id = mb.id AND p.status = 'completed'
            WHERE t.landlord_id = %s AND t.is_active = TRUE 
            AND mb.bill_month = %s
        """, (landlord_id, latest_month))
        row = cur.fetchone()
        return row[0] if row else 0



def get_paid_tenants_count(landlord_id):
    latest_month = get_latest_bill_month(landlord_id)
    if not latest_month: return 0
    with get_db().cursor() as cur:
        cur.execute("""
            SELECT COUNT(DISTINCT mb.id)
            FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            JOIN payments p ON p.monthly_bills_id = mb.id AND p.status = 'completed'
            WHERE t.landlord_id = %s AND t.is_active = TRUE 
            AND mb.bill_month = %s
            GROUP BY mb.id, mb.total_amount
            HAVING SUM(p.amount_paid) >= mb.total_amount
        """, (landlord_id, latest_month))
        return len(cur.fetchall())



def get_overdue_tenants_count(landlord_id):
    latest_month = get_latest_bill_month(landlord_id)
    if not latest_month: return 0
    with get_db().cursor() as cur:
        cur.execute("""
            SELECT COUNT(DISTINCT mb.id)
            FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            LEFT JOIN payments p ON p.monthly_bills_id = mb.id AND p.status = 'completed'
            WHERE t.landlord_id = %s AND t.is_active = TRUE 
            AND mb.bill_month = %s
            AND mb.due_date < CURRENT_DATE
            GROUP BY mb.id, mb.total_amount
            HAVING COALESCE(SUM(p.amount_paid), 0) < mb.total_amount
        """, (landlord_id, latest_month))
        return len(cur.fetchall())


def get_financials_data(landlord_id, filter_type='all'):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        query = """
            SELECT 
                p.id,
                p.tenant_id,
                COALESCE(p.amount_paid, 0) as amount_paid,
                p.paid_at,
                p.payment_method,
                p.transaction_code,
                p.payment_type,
                p.notes,
                p.monthly_bills_id as bill_id,
                t.tenant_name,
                CONCAT(pr.property_name, ' / ', un.unit_number) as prop_unit,
                COALESCE(mb.total_amount, 0) as bill_amount,
                mb.bill_month,
                mb.due_date,
                mb.status as bill_status,
                COALESCE((mb.total_amount - COALESCE(pay_sum.paid, 0)), 0) as balance
            FROM payments p
            JOIN tenants t ON p.tenant_id = t.id
            JOIN units un ON t.unit_id = un.id
            JOIN properties pr ON un.property_id = pr.id
            LEFT JOIN monthly_bills mb ON p.monthly_bills_id = mb.id
            LEFT JOIN (
                SELECT monthly_bills_id, SUM(amount_paid) as paid 
                FROM payments WHERE status='completed' GROUP BY monthly_bills_id
            ) pay_sum ON mb.id = pay_sum.monthly_bills_id
            WHERE t.landlord_id = %s
        """
        
        if filter_type == 'rent':
            query += " AND p.payment_type = 'RENT'"
        elif filter_type == 'deposit':
            query += " AND p.payment_type = 'DEPOSIT'"
        
        query += " ORDER BY p.paid_at DESC LIMIT 100"
        cur.execute(query, (landlord_id,))
        return cur.fetchall()
                    


def get_landlord_stats():
    db = get_db()
    with db.cursor() as cur:
        bill_month = date.today().replace(day=1)
        
        cur.execute("""
            SELECT 
                COALESCE(SUM(mb.total_amount), 0) as total_billed,
                COALESCE(SUM(p.amount_paid), 0) as total_collected,
                COALESCE(SUM(mb.total_amount), 0) - COALESCE(SUM(p.amount_paid), 0) as total_outstanding
            FROM monthly_bills mb
            LEFT JOIN payments p ON mb.id = p.monthly_bills_id AND p.status = 'completed'
            WHERE mb.bill_month = %s
        """, (bill_month,))
        
        billed, collected, outstanding = cur.fetchone()
        
        # Get tenant counts
        cur.execute("""
            SELECT 
                COUNT(*) FILTER (WHERE mb.status = 'fully_paid') as paid,
                COUNT(*) FILTER (WHERE mb.status = 'overdue') as overdue
            FROM monthly_bills mb WHERE mb.bill_month = %s
        """, (bill_month,))
        paid, overdue = cur.fetchone()
        
        return {
            'total_collected': collected,
            'total_outstanding': outstanding,
            'paid_tenants': paid,
            'overdue_tenants': overdue,
            'total_billed': billed
        }



def get_monthly_collections(landlord_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        query = """
            SELECT 
                TO_CHAR(mb.bill_month, 'Mon YYYY') as month_name,
                DATE_TRUNC('month', mb.bill_month) as month_date,
                COALESCE(SUM(mb.total_amount), 0) as expected_rent,  -- <-- key name
                COALESCE(SUM(pay_sum.paid), 0) as collected
            FROM monthly_bills mb
            JOIN tenants t ON mb.tenant_id = t.id
            LEFT JOIN (
                SELECT monthly_bills_id, SUM(amount_paid) as paid 
                FROM payments WHERE status='completed' AND payment_type='RENT'
                GROUP BY monthly_bills_id
            ) pay_sum ON mb.id = pay_sum.monthly_bills_id
            WHERE t.landlord_id = %s
            GROUP BY DATE_TRUNC('month', mb.bill_month), TO_CHAR(mb.bill_month, 'Mon YYYY')
            ORDER BY month_date DESC
            LIMIT 12
        """
        cur.execute(query, (landlord_id,))
        rows = cur.fetchall()
        for r in rows:
            r['balance'] = r['expected_rent'] - r['collected']
            r['collection_rate'] = round((r['collected'] / r['expected_rent'] * 100), 1) if r['expected_rent'] > 0 else 0
        return rows


def get_collections_by_property(landlord_id):
    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        query = """
            SELECT 
                pr.property_name,
                COUNT(DISTINCT un.id) as units,
                COALESCE(SUM(mb.total_amount), 0) as expected,
                COALESCE(SUM(pay_sum.paid), 0) as collected
            FROM properties pr
            JOIN units un ON pr.id = un.property_id
            JOIN tenants t ON un.id = t.unit_id
            LEFT JOIN monthly_bills mb ON t.id = mb.tenant_id
            LEFT JOIN (
                SELECT monthly_bills_id, SUM(amount_paid) as paid 
                FROM payments WHERE status='completed' AND payment_type='RENT'
                GROUP BY monthly_bills_id
            ) pay_sum ON mb.id = pay_sum.monthly_bills_id
            WHERE pr.landlord_id = %s
            GROUP BY pr.id, pr.property_name
            ORDER BY collected DESC
        """
        cur.execute(query, (landlord_id,))
        rows = cur.fetchall()
        for r in rows:
            r['outstanding'] = r['expected'] - r['collected']
        return rows
    


def generate_monthly_bills(landlord_id, bill_month=None, due_date=None):
    from datetime import date, timedelta
    if bill_month is None:
        today = date.today()
        bill_month = date(today.year, today.month, 1)
    
        due_date = date(bill_month.year, bill_month.month, 5)

    with get_db().cursor(cursor_factory=RealDictCursor) as cur:
        # Check if already generated
        cur.execute("""
            SELECT 1 FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            WHERE t.landlord_id = %s AND mb.bill_month = %s LIMIT 1
        """, (landlord_id, bill_month))
        if cur.fetchone():
            return "Bills already generated for this month"

        # Get tenants with fees + unit_id for water lookup
        cur.execute("""
            SELECT 
                t.id as tenant_id,
                u.id as unit_id,
                u.rent_amount, 
                u.maintenance_fee, 
                u.security_fee, 
                u.garbage_fee
            FROM tenants t 
            JOIN units u ON u.id = t.unit_id
            WHERE t.is_active = TRUE AND t.landlord_id = %s  
            AND NOT EXISTS (
                SELECT 1 FROM monthly_bills mb 
                WHERE mb.tenant_id = t.id AND mb.bill_month = %s
            )
        """, (landlord_id, bill_month))
        tenants = cur.fetchall()

        count = 0
        for tenant in tenants:
            tenant_id = tenant['tenant_id']
            unit_id = tenant['unit_id']
            rent = float(tenant['rent_amount'] or 0)
            maint = float(tenant['maintenance_fee'] or 0)
            security = float(tenant['security_fee'] or 0)
            garbage = float(tenant['garbage_fee'] or 0)
    
            # GET WATER BILL from water_readings
            cur.execute("""
                SELECT COALESCE(SUM(amount), 0) as water_amount 
                FROM water_readings 
                WHERE unit_id = %s AND reading_month = %s
            """, (unit_id, bill_month))
            water = float(cur.fetchone()['water_amount'] or 0)
    
            other = 0
            deposit_to_add = 0
            total = rent + water + maint + security + garbage + other + deposit_to_add

            print(f"Generating bill for tenant {tenant_id} with due_date: {due_date}")
            # INSERT - EXACT columns from your \d monthly_bills
            cur.execute("""
                INSERT INTO monthly_bills 
                (tenant_id, bill_month, rent_amount, water_bill, maintenance_fee, 
                security_fee, garbage_fee, other_payments, deposit_to_add, total_amount, due_date, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'unpaid')
                ON CONFLICT (tenant_id, bill_month) DO UPDATE SET
                    rent_amount = EXCLUDED.rent_amount,
                    water_bill = EXCLUDED.water_bill,
                    maintenance_fee = EXCLUDED.maintenance_fee,
                    security_fee = EXCLUDED.security_fee,
                    garbage_fee = EXCLUDED.garbage_fee,
                    other_payments = EXCLUDED.other_payments,
                    deposit_to_add = EXCLUDED.deposit_to_add,
                    total_amount = EXCLUDED.total_amount,
                    due_date = EXCLUDED.due_date
            """, (tenant_id, bill_month, rent, water, maint, security, garbage, other, deposit_to_add, total, due_date))
            count += 1
        
        get_db().commit()
    return f"Generated {count} bills for {bill_month.strftime('%B %Y')}"




    






























    


















