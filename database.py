import psycopg2
import os
import json

from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from flask import g
load_dotenv()

# establish connection to Postgres
conn = psycopg2.connect(host='localhost',port='5432',user='postgres',password='Hussna15#',dbname='kodiauto')


def get_db():
    return conn


ALLOWED_TABLES = {'users', 'landlords', 'tenants', 'properties', 'units', 'payments', 'monthly_bills'}

# ============ FETCH ============
def get_users():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select * from users order by id desc")
        return cur.fetchall()



def get_landlords():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select l.*, u.full_name, u.email from landlords l join users u on u.id = l.user_id")
        return cur.fetchall()

def get_tenants():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select t.*, u.full_name, u.email, u.phone from tenants t join users u on u.id = t.user_id")
        return cur.fetchall()

def get_properties(landlord_id):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('select * from properties where landlord_id = %s order by id desc', (landlord_id,))
        return cur.fetchall()

def get_units(property_id):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('select * from units where property_id = %s order by id', (int(property_id),))
        return cur.fetchall()

def get_payments():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT 
                t.id as tenant_id,
                t.tenant_name,
                prop.property_name || ' / ' || u.unit_number as prop_unit,
                mb.total_amount,
                pay.amount_paid,
                (mb.total_amount - pay.amount_paid) as balance,
                pay.paid_at::text as due_date,
                mb.status
            FROM payments pay
            JOIN monthly_bills mb ON mb.id = pay.monthly_bills_id
            JOIN tenants t ON t.id = mb.tenant_id
            JOIN units u ON u.id = t.unit_id
            JOIN properties prop ON prop.id = u.property_id
            ORDER BY pay.paid_at DESC
        """)
        return cur.fetchall()

def get_monthly_bills():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select mb.*, u.full_name from monthly_bills mb join tenants t on t.id = mb.tenant_id join users u on u.id = t.user_id order by mb.bill_month desc")
        return cur.fetchall()

def get_data(table):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if table not in ALLOWED_TABLES:
            raise ValueError("Invalid table name")
        cur.execute(f"select * from {table}")
        return cur.fetchall()

# ============ INSERT ============
def insert_users(user_tuple):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # user_tuple = (full_name, email, phone, role, password_hash)
        cur.execute("insert into users(full_name,email,phone,role,password) values(%s,%s,%s,%s,%s) RETURNING id", user_tuple)
        new_id = cur.fetchone()['id']
        conn.commit()
        return new_id


def insert_landlords(user_id, bank_details_dict):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        bank_details_json = json.dumps(bank_details_dict)
        cur.execute("insert into landlords(user_id,bank_details) values(%s,%s)", (user_id, bank_details_json))
        conn.commit()

def insert_properties(property_tuple):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # (landlord_id, property_name, location)
        cur.execute("insert into properties(landlord_id,property_name,location) values(%s,%s,%s) RETURNING id", property_tuple)
        new_id = cur.fetchone()['id']
        conn.commit()
        return new_id

def insert_units(property_id, unit_number, rent_amount, is_occupied):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("insert into units(property_id, unit_number, rent_amount, is_occupied) values (%s, %s, %s, %s)", 
                    (int(property_id), unit_number, float(rent_amount), is_occupied))
        conn.commit()

def insert_tenants(tenant_tuple):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # (user_id, unit_id, lease_start_date, lease_end_date, deposit_amount, is_active)
        cur.execute("insert into tenants(user_id,unit_id,lease_start_date,lease_end_date,deposit_amount,is_active,tenant_name,email,phone) values(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id", tenant_tuple)
        new_id = cur.fetchone()['id']
        cur.execute("UPDATE units SET is_occupied = TRUE WHERE id = %s", (tenant_tuple[1],))
        conn.commit()
        return new_id

def insert_monthly_bills(monthly_tuple):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # (tenant_id, bill_month, total_amount, water_bill, maintenance_fee, security_fee, other_payments, due_date, status)
        cur.execute("insert into monthly_bills(tenant_id,bill_month,total_amount,water_bill,maintenance_fee,security_fee,other_payments,due_date,status) values(%s, %s, %s, %s, %s, %s, %s, %s, %s)", monthly_tuple)
        conn.commit() 

def insert_payments(payment_tuple):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # (monthly_bills_id, amount_paid, payment_date, payment_method, transaction_code, status, notes)
        cur.execute("insert into payments(monthly_bills_id,amount_paid,payment_date,payment_method,transaction_code,status,notes) values(%s, %s, %s, %s, %s, %s, %s)", payment_tuple)
    # update bill status if fully paid
        cur.execute("UPDATE monthly_bills SET status='fully_paid' WHERE id=%s AND total_amount <= (SELECT COALESCE(SUM(amount_paid),0) FROM payments WHERE monthly_bills_id=%s)", (payment_tuple[0], payment_tuple[0]))
        conn.commit() 


# ============ CHECKS / REPORTS ============
def check_user_exists(email):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select * from users where email = %s", (email,))
        return cur.fetchone()

def get_total_collected():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT COALESCE(SUM(amount_paid), 0) FROM payments")
        return cur.fetchone()['coalesce']

def get_total_outstanding():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # Outstanding = sum of unpaid portion of all monthly_bills for active tenants
        cur.execute("""
            SELECT COALESCE(SUM(mb.total_amount - COALESCE(pay.paid, 0)), 0) as outstanding
            FROM monthly_bills mb
            JOIN tenants t ON t.id = mb.tenant_id
            LEFT JOIN (
                SELECT monthly_bills_id, SUM(amount_paid) as paid
                FROM payments
                GROUP BY monthly_bills_id
            ) pay ON pay.monthly_bills_id = mb.id
            WHERE t.is_active = TRUE AND mb.status!= 'fully_paid'
        """)
        return cur.fetchone()['outstanding']

def get_paid_tenants_count():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # Count tenants with current month fully paid
        cur.execute("""
            SELECT COUNT(DISTINCT t.id) as cnt
            FROM tenants t
            JOIN monthly_bills mb ON mb.tenant_id = t.id
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id
            WHERE t.is_active = TRUE 
            AND mb.bill_month = DATE_TRUNC('month', CURRENT_DATE)
            GROUP BY t.id, mb.total_amount
            HAVING COALESCE(SUM(pay.amount_paid), 0) >= mb.total_amount
        """)
        return len(cur.fetchall())

def get_overdue_tenants_count():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT COUNT(DISTINCT t.id) as cnt
            FROM tenants t
            JOIN monthly_bills mb ON mb.tenant_id = t.id
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id
            WHERE t.is_active = TRUE 
            AND mb.bill_month = DATE_TRUNC('month', CURRENT_DATE)
            GROUP BY t.id, mb.total_amount
            HAVING COALESCE(SUM(pay.amount_paid), 0) < mb.total_amount
        """)
        return len(cur.fetchall())

def get_monthly_report():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT
                TO_CHAR(mb.bill_month, 'YYYY-MM') as month,
                SUM(mb.total_amount) as expected,
                COALESCE(SUM(pay.amount_paid), 0) as collected,
                SUM(mb.total_amount) - COALESCE(SUM(pay.amount_paid), 0) as balance
            FROM monthly_bills mb
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id
            GROUP BY TO_CHAR(mb.bill_month, 'YYYY-MM')
            ORDER BY month DESC LIMIT 12
        """)
        return cur.fetchall()

def get_property_report():
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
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
            LEFT JOIN payments pay ON pay.monthly_bills_id = mb.id
            GROUP BY prop.id, prop.property_name
            ORDER BY prop.property_name
        """)
        return cur.fetchall()


def get_tenants_status(user_id):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT 
                t.id,
                t.tenant_name,
                t.email,
                t.phone,
                u.unit_number,
                prop.property_name,
                u.rent_amount,
                COALESCE(SUM(pay.amount_paid), 0) AS total_paid,
                CASE 
                    WHEN COALESCE(SUM(pay.amount_paid), 0) >= u.rent_amount THEN 'fully_paid'
                    ELSE 'overdue' 
                END AS status
            FROM tenants t
            JOIN units u ON u.id = t.unit_id
            JOIN properties prop ON prop.id = u.property_id
            LEFT JOIN payments pay ON pay.monthly_bills_id IN (
                SELECT id FROM monthly_bills WHERE tenant_id = t.id 
                AND bill_month = DATE_TRUNC('month', CURRENT_DATE)
            )
            WHERE prop.landlord_id = %s AND t.is_active = TRUE
            GROUP BY t.id, t.tenant_name, t.email, t.phone, u.unit_number, prop.property_name, u.rent_amount
            ORDER BY prop.property_name, u.unit_number
        """, (user_id,))
        return cur.fetchall()






























    


















