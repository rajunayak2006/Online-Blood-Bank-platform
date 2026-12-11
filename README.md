# LifePulse – Online Blood Bank Platform

LifePulse connects donors, patients, hospitals, and blood bank administrators. The original Flask/MySQL application remains in the repository for reference; the active full-stack application is the React, Express, and MongoDB implementation.

## Requirements

- Node.js 20 or newer and npm
- MongoDB Community Server running locally, or a MongoDB Atlas connection string

## Setup

1. Add `MONGODB_URI` and a private `JWT_SECRET` (32+ random characters recommended) to `.env`. Use `.env.example` as a reference; keep any existing environment values you still need.
2. Install packages: `npm install`
3. Initialize the database with the sample accounts and starter records: `npm run seed`
4. Start the API and React development server together: `npm run dev`
5. Open `http://localhost:5173`. The API runs at `http://localhost:5001/api`; `GET /api/health` reports database connectivity.

For a production frontend bundle run `npm run build`. Set `CLIENT_ORIGIN` to the deployed frontend origin and `PORT` as needed before starting the API with `npm start`.

## Demo accounts

- Admin: `admin@bloodbank.org` / `Admin@123`
- Donor: `arjun.mehta@example.com` / `Donor@123`
- Patient: `rahul.kapoor@example.com` / `Patient@123`

`npm run seed` clears and recreates the LifePulse collections. Run it only against a fresh development database; it is destructive to data in the configured database.

## Features

- JWT-backed login, registration, and role-protected APIs for donors, patients, and administrators.
- Donor registration and profile changes, availability controls, donor verification, request response and fulfillment, eligibility tracking, and donation history.
- Patient blood-group and location search, blood requests, linked donor inquiries, conversations, request tracking and cancellation.
- Blood bank inventory snapshots, threshold management, donation recording, and admin request fulfillment controls.
- Admin overview, status analytics, donor and patient account controls, request moderation, inventory updates, contact inquiry review, and donation entry.
- Public inventory, donor search, standalone blood requests, and contact form.

The former Python app can still be run with its original instructions, though it uses a separate MySQL database and is not connected to the new React application.
