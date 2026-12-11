"""End-to-end integration test suite for Online Blood Bank Platform."""

import sys
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import app as blood_app
from database import check_db_connection, execute_query, init_db, query_one


class OnlineBloodBankTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ok, err = check_db_connection()
        if not ok:
            raise RuntimeError(
                f"MySQL database 'online_blood_bank' is not ready ({err}). "
                "Update DB_PASSWORD in .env and run 'python database.py' first."
            )
        blood_app.app.config["TESTING"] = True
        cls.test_donor_email = "test.e2e.donor@example.com"
        cls.test_patient_email = "test.e2e.patient@example.com"
        cls._cleanup_test_records()

    @classmethod
    def tearDownClass(cls):
        cls._cleanup_test_records()

    @classmethod
    def _cleanup_test_records(cls):
        execute_query(
            "DELETE FROM users WHERE email IN (%s, %s)",
            (cls.test_donor_email, cls.test_patient_email),
        )
        execute_query(
            "DELETE FROM blood_requests WHERE requester_email = %s",
            (cls.test_patient_email,),
        )
        execute_query(
            "DELETE FROM contact_messages WHERE email = %s",
            ("test.e2e.contact@example.com",),
        )

    def setUp(self):
        self.client = blood_app.app.test_client()

    def _login(self, email: str, password: str, expected_role: str = ""):
        return self.client.post(
            "/login",
            data={
                "email": email,
                "password": password,
                "expected_role": expected_role,
            },
            follow_redirects=True,
        )

    def test_01_public_pages_render(self):
        public_routes = [
            "/",
            "/about",
            "/register",
            "/register/donor",
            "/register/patient",
            "/login",
            "/search-donors",
            "/search-donors?blood_group=O%2B&location=Bengaluru",
            "/blood-request",
            "/availability",
            "/donation-history",
            "/contact",
        ]
        for route in public_routes:
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200, f"Route {route} failed with {res.status_code}")

        self.assertIn(b"Donate Blood", self.client.get("/").data)

    def test_02_api_public_endpoints(self):
        avail_res = self.client.get("/api/availability")
        self.assertEqual(avail_res.status_code, 200)
        payload = avail_res.get_json()
        self.assertEqual(len(payload["blood_groups"]), 8)

        search_res = self.client.get("/api/donors/search?blood_group=O%2B")
        self.assertEqual(search_res.status_code, 200)
        self.assertIn("donors", search_res.get_json())

    def test_03_role_access_guards(self):
        for protected in ("/donor/dashboard", "/patient/dashboard", "/admin/dashboard", "/api/admin/stats"):
            res = self.client.get(protected)
            self.assertEqual(res.status_code, 302)
            self.assertIn("/login", res.headers["Location"])

    def test_04_donor_registration_login_and_profile(self):
        reg_res = self.client.post(
            "/register",
            data={
                "role": "donor",
                "full_name": "E2E Test Donor",
                "email": self.test_donor_email,
                "phone": "+91 98111 22334",
                "location": "Mysuru",
                "password": "TestPassword123",
                "confirm_password": "TestPassword123",
                "blood_group": "O+",
                "age": "26",
                "weight_kg": "68",
                "gender": "Male",
                "availability": "Available",
                "address": "Vijayanagar, Mysuru",
                "medical_notes": "Healthy test donor",
            },
            follow_redirects=True,
        )
        self.assertEqual(reg_res.status_code, 200)
        self.assertIn(b"Donor account created successfully", reg_res.data)

        login_res = self._login(self.test_donor_email, "TestPassword123", "donor")
        self.assertEqual(login_res.status_code, 200)
        self.assertIn(b"Welcome, E2E Test Donor", login_res.data)

        toggle_res = self.client.post("/donor/toggle-availability", follow_redirects=True)
        self.assertIn(b"Unavailable", toggle_res.data)

        # Cross-role guard: donor cannot open admin dashboard
        admin_block = self.client.get("/admin/dashboard", follow_redirects=True)
        self.assertIn(b"permission", admin_block.data.lower())

        self.client.get("/logout", follow_redirects=True)

    def test_05_patient_registration_search_request_and_contact_donor(self):
        reg_res = self.client.post(
            "/register",
            data={
                "role": "patient",
                "full_name": "E2E Test Patient",
                "email": self.test_patient_email,
                "phone": "+91 98222 33445",
                "location": "Bengaluru",
                "password": "TestPassword123",
                "confirm_password": "TestPassword123",
                "blood_group": "O+",
                "age": "40",
                "gender": "Female",
                "hospital_name": "Manipal Hospital",
                "emergency_contact": "+91 98222 33449",
                "medical_condition": "Surgery standby",
            },
            follow_redirects=True,
        )
        self.assertEqual(reg_res.status_code, 200)
        self.assertIn(b"Patient account created successfully", reg_res.data)

        login_res = self._login(self.test_patient_email, "TestPassword123", "patient")
        self.assertIn(b"Welcome, E2E Test Patient", login_res.data)

        # Contact seeded donor #1 (Arjun Mehta, O+)
        contact_res = self.client.post(
            "/contact-donor/1",
            data={
                "subject": "E2E Urgent Request",
                "message": "Need 1 unit of O+ at Manipal Hospital tomorrow.",
                "create_request": "1",
                "units_needed": "1",
                "urgency": "Urgent",
            },
            follow_redirects=True,
        )
        self.assertEqual(contact_res.status_code, 200)
        self.assertIn(b"Your message has been sent", contact_res.data)

        # Submit standalone blood request
        req_res = self.client.post(
            "/blood-request",
            data={
                "requester_name": "E2E Test Patient",
                "requester_email": self.test_patient_email,
                "blood_group": "A+",
                "units_needed": "2",
                "urgency": "Critical",
                "hospital_name": "Apollo Hospital",
                "location": "Bengaluru",
                "contact_phone": "+91 98222 33445",
                "required_date": "2026-12-15",
                "reason": "E2E integration test",
            },
            follow_redirects=True,
        )
        self.assertEqual(req_res.status_code, 200)
        self.assertIn(b"submitted successfully", req_res.data)
        self.client.get("/logout", follow_redirects=True)

    def test_06_admin_dashboard_analytics_and_management(self):
        login_res = self._login("admin@bloodbank.org", "Admin@123", "admin")
        self.assertEqual(login_res.status_code, 200)
        self.assertIn(b"Blood Bank Operations", login_res.data)

        stats_res = self.client.get("/api/admin/stats")
        self.assertEqual(stats_res.status_code, 200)
        stats_json = stats_res.get_json()
        self.assertIn("availability", stats_json)
        self.assertIn("monthly_donations", stats_json)
        self.assertIn("request_breakdown", stats_json)

        # Verify test donor created in test_04
        test_donor = query_one(
            """
            SELECT d.id, d.is_verified FROM donors d
            JOIN users u ON u.id = d.user_id
            WHERE u.email = %s
            """,
            (self.test_donor_email,),
        )
        if test_donor:
            ver_res = self.client.post(
                f"/admin/donor/{test_donor['id']}/verify", follow_redirects=True
            )
            self.assertEqual(ver_res.status_code, 200)
            self.assertIn(b"Verified", ver_res.data)

        self.client.get("/logout", follow_redirects=True)

    def test_07_contact_us_submission(self):
        res = self.client.post(
            "/contact",
            data={
                "name": "E2E Contact User",
                "email": "test.e2e.contact@example.com",
                "phone": "+91 99000 11223",
                "subject": "Integration Test Inquiry",
                "message": "Testing contact us persistence into MySQL database.",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Thank you for reaching out", res.data)

    def test_08_donor_accept_complete_and_admin_inventory(self):
        # Login as test donor created in test_04 and toggle back Available
        self._login(self.test_donor_email, "TestPassword123", "donor")
        self.client.post("/donor/toggle-availability", follow_redirects=True)

        # Find an open Pending A+ request created in test_05
        req_row = query_one(
            "SELECT id FROM blood_requests WHERE requester_email = %s AND blood_group = 'A+' LIMIT 1",
            (self.test_patient_email,),
        )
        self.assertIsNotNone(req_row)

        # Donor accepts and completes the request
        acc_res = self.client.post(
            f"/donor/request/{req_row['id']}/respond",
            data={"action": "accept", "response_note": "On my way"},
            follow_redirects=True,
        )
        self.assertEqual(acc_res.status_code, 200)
        self.assertIn(b"accepted blood request", acc_res.data.lower())

        comp_res = self.client.post(
            f"/donor/request/{req_row['id']}/complete",
            follow_redirects=True,
        )
        self.assertEqual(comp_res.status_code, 200)
        self.assertIn(b"marked as Fulfilled", comp_res.data)
        self.client.get("/logout", follow_redirects=True)

        # Admin updates inventory and checks donation history
        self._login("admin@bloodbank.org", "Admin@123", "admin")
        inv_res = self.client.post(
            "/admin/inventory/update",
            data={"blood_group": "A+", "units_available": "24", "min_threshold": "8"},
            follow_redirects=True,
        )
        self.assertEqual(inv_res.status_code, 200)
        self.assertIn(b"updated to 24 unit(s)", inv_res.data)
        self.client.get("/logout", follow_redirects=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
