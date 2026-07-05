# HousnyRentals
*Rental Management System for Kenyan Landlords & Property Managers*

Stop tracking rent in notebooks and WhatsApp chats. kodiAuto is a full-stack web app that automates rent collection, tenant management, maintenance tracking, and financial reporting for small to medium rental properties in Kenya.

## Problems It Solves
1. *Paper Trail Chaos* → Centralized cloud database for tenants, leases, and payments. No more lost records.
2. *Manual Reconciliation* → Track M-Pesa payments automatically. System marks rent as “Paid” and generates receipts.
3. *Maintenance Tracking* → Tenants submit requests through the app. Landlords assign status: Pending → In Progress → Resolved.
4. *Financial Blind Spots* → Auto-calculate Net Operating Income:  
   `NOI = (Gross Rent – Vacancy Losses) – Operating Expenses`
5. *Communication Gaps* → Automated SMS/push reminders 3 days before rent is due.

## Tech Stack
- *Frontend*: HTML, Jinja2, Bootstrap 5, JavaScript   
- *Backend*: Python, Flask
- *Database*: PostgreSQL  
- *Payments*: M-Pesa API integration planned

## Key Features
- Landlord dashboard to manage properties and units
- Role-based access for landlords and tenants
- Automated rent calculation: `B = Σ(Rent + Fees) – Σ(Payments)`
- Payment history and digital receipts
- Financial reports for landlords

## Database Schema
PostgreSQL database with normalized relations for scalability and data integrity.

### Entity Relationships
- `users` 1-M `properties`: A user (with the 'landlord' role) can own multiple properties.
- `properties` 1-M `units`: One property contains multiple units (e.g., individual apartments or rooms).
- `units` 1-M `tenants`: A unit can have a history of many tenants, but only one "active" tenant at a time (as controlled by the is_active flag).
- `tenants` 1-M `monthly_bills`: Each tenant has multiple monthly bills generated over the duration of their lease.
- `monthly_bills` M-1 `payments`: A single bill can have multiple payment entries if a tenant pays in installments

 
### Example Table
```sql
CREATE TABLE units ( 
  id SERIAL PRIMARY KEY, 
  property_id INTEGER NOT NULL REFERENCES properties(id) ON UPDATE CASCADE ON DELETE RESTRICT, 
  unit_number VARCHAR(50) NOT NULL, 
  rent_amount DECIMAL(10, 2) NOT NULL, 
  is_occupied BOOLEAN DEFAULT FALSE
);
```
Full schema in `/db/schema.sql`.

## Environment Variables
Create a `.env` file in the project root with the following:

```env
DB_HOST=localhost
DB_USER=postgres
DB_PASS=your_password
DB_NAME=kodiauto
PORT=5000
```

## Getting Started
1. Clone the repo: `git clone https://github.com/housnykay97/HousnyRentals`
2. Install dependencies: `npm install`
3. Set up `.env` with your PostgreSQL credentials
4. Run migrations: `npm run migrate`
5. Start the app: `npm run dev`

## Screenshots
*Dashboard and tenant management screenshots once UI is ready*

  




