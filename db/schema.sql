CREATE TYPE user_role AS ENUM ('admin', 'landlord', 'tenant');  for users.role

CREATE TYPE bill_status AS ENUM ('unpaid', 'partially_paid', 'fully_paid', 'overdue');  for monthly_bills.status

CREATE TYPE payment_method AS ENUM ('MPESA', 'Bank Transfer', 'Cash', 'pesalink'); for payments.payment_method

CREATE TYPE payment_status AS ENUM ('pending', 'completed', 'failed', 'refunded'); for payments.status

CREATE TABLE users ( 
  id SERIAL PRIMARY KEY, 
  full_name VARCHAR(255) NOT NULL, 
  email VARCHAR(255) UNIQUE NOT NULL, 
  phone VARCHAR(100) NOT NULL, 
  role user_role DEFAULT 'landlord',
  password VARCHAR(255) NOT NULL
);

CREATE TABLE landlords (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    bank_details VARCHAR(255)
);

CREATE TABLE properties ( 
  id SERIAL PRIMARY KEY, 
  landlord_id INTEGER NOT NULL REFERENCES landlords(id) ON UPDATE CASCADE ON DELETE RESTRICT, 
  property_name VARCHAR(255) NOT NULL, 
  location VARCHAR(100) NOT NULL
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
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    unit_id INTEGER NOT NULL REFERENCES units(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    lease_start_date DATE NOT NULL,
    lease_end_date DATE NOT NULL,
    deposit_amount DECIMAL(10, 2),
    is_active BOOLEAN DEFAULT TRUE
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


SELECT enumlabel FROM pg_enum JOIN pg_type ON pg_enum.enumtypid = pg_type.oid WHERE pg_type.typname = 'bill_status';



  