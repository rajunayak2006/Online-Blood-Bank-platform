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


## Deploy to Render (demo)

`render.yaml` configures one Render web service to build the React app and serve it with the Express API at one URL. It uses Render's free plan in Singapore. Free web services sleep after 15 minutes of inactivity and Render says they are for demos and hobby projects, not production workloads.

1. Create an Atlas Free cluster and database user. Add your current computer's IP in Atlas Network Access. The free cluster is limited to 512 MB.
2. Put the Atlas URI and the first admin's `ADMIN_NAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_PHONE`, and `ADMIN_LOCATION` in the ignored local `.env` file. Do not add secrets to Git or paste them into chat. Run `npm run setup:production` once. It creates the eight empty inventory groups and the first admin, without sample users or patient data.
3. In Render, create a Blueprint from this GitHub repository and `render.yaml`; provide the same `MONGODB_URI`. Render generates `JWT_SECRET`.
4. In Atlas Network Access, allow the outbound IP ranges listed in the Render service's **Connect > Outbound** tab. If the first deploy cannot reach Atlas, add these ranges and redeploy. Do not use `0.0.0.0/0`, which permits connections from any IP.
5. Open the Render service URL and check `/api/health` for database connectivity.

Do not run `npm run seed` against a production database: it deletes and recreates collections with demo credentials and sample records. This project is a demo and lacks the security, privacy, compliance, and operational controls needed for real patient information.
