CREATE TYPE user_role AS ENUM ('admin', 'landlord', 'tenant');  for users.role

CREATE TYPE bill_status AS ENUM ('unpaid', 'partially_paid', 'fully_paid', 'overdue');  for monthly_bills.status

CREATE TYPE payment_method AS ENUM ('MPESA', 'Bank Transfer', 'Cash', 'pesalink'); for payments.payment_method

CREATE TYPE payment_status AS ENUM ('pending', 'completed', 'failed', 'refunded'); for payments.status

ALTER TABLE payments ADD CONSTRAINT chk_payment_type CHECK (payment_type IN ('RENT', 'DEPOSIT', 'OTHER_FEE'));


CREATE TABLE users ( 
  id SERIAL PRIMARY KEY, 
  full_name VARCHAR(255) NOT NULL, 
  email VARCHAR(255) UNIQUE NOT NULL, 
  phone VARCHAR(100) NOT NULL, 
  role user_role DEFAULT 'landlord',
  password VARCHAR(255) NOT NULL,
  must_change_password BOOLEAN DEFAULT FALSE
);

CREATE TABLE landlords (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
);

CREATE TABLE properties ( 
  id SERIAL PRIMARY KEY, 
  landlord_id INTEGER NOT NULL REFERENCES landlords(id) ON UPDATE CASCADE ON DELETE RESTRICT, 
  property_name VARCHAR(255) NOT NULL, 
  location VARCHAR(100) NOT NULL,
  bank_name VARCHAR(100), 
  account_name VARCHAR(100), 
  account_number VARCHAR(50), 
  branch VARCHAR(100)
);

CREATE TABLE units ( 
  id SERIAL PRIMARY KEY, 
  property_id INTEGER NOT NULL REFERENCES properties(id) ON UPDATE CASCADE ON DELETE RESTRICT, 
  unit_number VARCHAR(50) NOT NULL, 
  rent_amount DECIMAL(10, 2) NOT NULL, 
  is_occupied BOOLEAN DEFAULT FALSE
);

CREATE TABLE tenants (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    unit_id INTEGER NOT NULL REFERENCES units(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    lease_start_date DATE NOT NULL,
    lease_end_date DATE NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
    tenant_name VARCHAR(120),
    email VARCHAR(120),
    phone VARCHAR(20),
);
    
CREATE TABLE monthly_bills (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    bill_month DATE NOT NULL, -- To identify which month the bill is for (e.g., '2026-06-01')
    total_amount DECIMAL(10, 2) NOT NULL,
    water_bill DECIMAL(10, 2) DEFAULT 0,
    maintenance_fee DECIMAL(10, 2) DEFAULT 0,
    security_fee DECIMAL(10, 2) DEFAULT 0,
    other_payments DECIMAL(10, 2) DEFAULT 0,
    due_date DATE NOT NULL,
    status bill_status DEFAULT 'unpaid',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payments (
    id SERIAL PRIMARY KEY,
    monthly_bills_id INTEGER NOT NULL REFERENCES monthly_bills(id) ON DELETE CASCADE,
    amount_paid DECIMAL(10, 2) NOT NULL,
    payment_method payment_method NOT NULL,
    status payment_status DEFAULT 'pending',
    transaction_code VARCHAR(100) UNIQUE, -- for tracking M-PESA or bank refs
    notes TEXT,
    paid_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE water_meters (
    id SERIAL PRIMARY KEY,
    unit_id INTEGER UNIQUE REFERENCES units(id) ON DELETE CASCADE,
    meter_number VARCHAR(50),
    rate_per_unit NUMERIC DEFAULT 50
);

CREATE TABLE water_readings (
    id SERIAL PRIMARY KEY,
    unit_id INTEGER REFERENCES units(id) ON DELETE CASCADE,
    reading_month DATE,
    previous_reading NUMERIC DEFAULT 0,
    current_reading NUMERIC NOT NULL,
    units_used NUMERIC GENERATED ALWAYS AS (current_reading - previous_reading) STORED,
    amount NUMERIC,
    UNIQUE(unit_id, reading_month)
);



We should add a *"Bulk Add Meters"* button for properties that all have the same rate.

*How it will work:*
1.  You pick a Property
2.  Enter 1 Rate for all units in that property
3.  Enter Initial Reading = 0 for all
4.  Click "Save All" → It creates meters for every unit in that property at once


 *Step 3: Add 2 buttons on Water Status page*
Replace your single button with this:

*When to use which:*
Button	When to use
**Bulk Add Meters**	New property. Setting rate + initial reading for all units for the first time
**Bulk Update Rates**	Water company increased from 50 to 65. Update all units in 1 click

TRUNCATE TABLE water_readings, water_meters, units, properties, tenants, landlords, users RESTART IDENTITY CASCADE;

<div class="container floating-badge-container">
    <div class="row justify-content-center g-4">
        <div class="col-md-4 col-sm-6">
            <div class="badge-card d-flex flex-column align-items-center" style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; border-radius: 16px; padding: 25px;">
                <i class="bi bi-building fs-2 mb-2"></i>
                <div class="fw-bold">Properties Managed</div>
                <div class="fs-2 fw-bold">{{ total_properties }}+</div>
            </div>
        </div>
        <div class="col-md-4 col-sm-6">
            <div class="badge-card d-flex flex-column align-items-center" style="background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); color: white; border-radius: 16px; padding: 25px;">
                <i class="bi bi-people-fill fs-2 mb-2"></i>
                <div class="fw-bold">Active Tenants</div>
                <div class="fs-2 fw-bold">{{ total_tenants }}+</div>
            </div>
        </div>
        <div class="col-md-4 col-sm-6">
            <div class="badge-card d-flex flex-column align-items-center" style="background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); color: white; border-radius: 16px; padding: 25px;">
                <i class="bi bi-cash-stack fs-2 mb-2"></i>
                <div class="fw-bold">Monthly Rent Value</div>
                <div class="fs-4 fw-bold">KSh {{ "{:,}".format(total_rent) }}+</div>
            </div>
        </div>
    </div>
</div>


<div class="container floating-badge-container">
    <div class="row justify-content-center g-4">
        <div class="col-md-4 col-sm-6">
            <div class="badge-card d-flex flex-column align-items-center"
                style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; border-radius: 16px; padding: 25px;">
                <i class="bi bi-building fs-2 mb-2"></i>
                <div class="fw-bold">Properties Managed</div>
                <div class="fs-2 fw-bold">{{ total_properties }}+</div>
            </div>
        </div>
        <div class="col-md-4 col-sm-6">
            <div class="badge-card d-flex flex-column align-items-center"
                style="background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); color: white; border-radius: 16px; padding: 25px;">
                <i class="bi bi-people-fill fs-2 mb-2"></i>
                <div class="fw-bold">Active Tenants</div>
                <div class="fs-2 fw-bold">{{ total_tenants }}+</div>
            </div>
        </div>
        <div class="col-md-4 col-sm-6">
            <div class="badge-card d-flex flex-column align-items-center"
                style="background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); color: white; border-radius: 16px; padding: 25px;">
                <i class="bi bi-cash-stack fs-2 mb-2"></i>
                <div class="fw-bold">Monthly Rent Value</div>
                <div class="fs-4 fw-bold">KSh {{ "{:,}".format(total_rent) }}+</div>
            </div>
        </div>
    </div>
</div>
