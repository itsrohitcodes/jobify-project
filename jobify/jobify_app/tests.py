from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.contrib.auth.hashers import check_password, make_password
from unittest.mock import patch
from urllib.error import URLError
import json

from .chatbot import get_chatbot_data, search_jobs, user_applied_check
from .models import AppliedJob, Customer, JobNotification, SavedJob
from .slm import OllamaUnavailable
from .views import normalize_arbeitnow_job, fetch_arbeitnow_jobs

# Create your tests here.


class ArbeitnowIntegrationTests(TestCase):
    def test_normalize_arbeitnow_job(self):
        job = normalize_arbeitnow_job({
            "slug": "python-developer-remote",
            "title": "Python Developer",
            "company_name": "Example Co",
            "description": "<p>Build <strong>Django</strong> applications.</p>",
            "location": "Berlin",
            "remote": True,
            "tags": ["Python", "Django"],
            "job_types": ["Full-time"],
            "url": "https://example.com/jobs/python",
            "created_at": 1760000000,
        })

        self.assertEqual(job["job_title"], "Python Developer")
        self.assertEqual(job["required_skills"], "Python, Django")
        self.assertEqual(job["employment_type"], "Full-Time")
        self.assertIn("Berlin", job["job_location"])
        self.assertIn("Remote", job["job_location"])
        self.assertEqual(job["source"], "Arbeitnow")

    @patch("jobify_app.views.urlopen")
    def test_fetch_arbeitnow_jobs_handles_api_error(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("offline")

        jobs, error = fetch_arbeitnow_jobs()

        self.assertEqual(jobs, [])
        self.assertIn("Unable to load", error)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class JobifyChatbotTests(TestCase):
    def setUp(self):
        self.admin = Customer.objects.create(
            username="admin",
            password=make_password("admin-password"),
            email="admin@example.com",
            mobile="1234567890",
            address="Admin address",
        )
        self.jobseeker = Customer.objects.create(
            username="rohit",
            password=make_password("user-password"),
            email="rohit@example.com",
            mobile="1234567891",
            address="User address",
        )
        self.other_customer = Customer.objects.create(
            username="other",
            password=make_password("other-password"),
            email="other@example.com",
            mobile="1234567892",
            address="Other address",
        )
        self.python_job = self._job("Python Developer", "Active")
        self.closed_job = self._job("Closed Python Role", "Closed")

    def _job(self, title, status):
        return JobNotification.objects.create(
            job_title=title,
            company_name="Example Company",
            job_description="Build software.",
            job_role="Engineer",
            required_skills="Python, Django",
            experience_required="0-2 years",
            job_location="Remote",
            employment_type="Full-Time",
            salary_package="Not disclosed",
            job_status=status,
            posted_by=self.admin,
        )

    def _login(self, username, password):
        return self.client.post(
            reverse("signin"),
            {"username": username, "password": password},
        )

    def _api(self, message):
        return self.client.post(
            reverse("chatbot_api"),
            data=json.dumps({"message": message}),
            content_type="application/json",
        )

    def test_chatbot_requires_a_sign_in_session(self):
        response = self._api("How many jobs are active?")

        self.assertEqual(response.status_code, 401)

    def test_signin_stores_customer_identity_in_session(self):
        response = self._login("admin", "admin-password")

        self.assertRedirects(response, reverse("admin_home"))
        self.assertEqual(self.client.session["customer_id"], self.admin.pk)

    def test_signup_hashes_password_and_user_can_sign_in(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "new-user",
                "password": "new-password",
                "email": "new-user@example.com",
                "mobile": "1234567893",
                "address": "New user address",
            },
        )

        customer = Customer.objects.get(username="new-user")
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(customer.password, "new-password")
        self.assertTrue(check_password("new-password", customer.password))

        response = self._login("new-user", "new-password")
        self.assertRedirects(response, reverse("jobseeker_home", args=["new-user"]))

    @patch("jobify_app.chatbot_views.generate_answer", side_effect=lambda q, r, i, data: json.dumps(data))
    @patch(
        "jobify_app.chatbot_views.interpret_question",
        return_value={
            "intent": "admin_stats", "query": "", "title": "", "company": "",
            "location": "", "skills": "", "employment_type": "", "job_title": "",
        },
    )
    def test_admin_gets_real_aggregate_statistics(self, _interpret, _answer):
        self._login("admin", "admin-password")
        AppliedJob.objects.create(customer=self.jobseeker, job=self.python_job)

        response = self._api("How many jobs and applications?")

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.json()["answer"])
        self.assertEqual(data["total_jobs"], 2)
        self.assertEqual(data["active_jobs"], 1)
        self.assertEqual(data["closed_jobs"], 1)
        self.assertEqual(data["total_applications"], 1)
        self.assertEqual(response.json()["role"], "Admin")

    @patch("jobify_app.chatbot_views.generate_answer", side_effect=lambda q, r, i, data: json.dumps(data))
    @patch(
        "jobify_app.chatbot_views.interpret_question",
        return_value={
            "intent": "admin_stats", "query": "", "title": "", "company": "",
            "location": "", "skills": "", "employment_type": "", "job_title": "",
        },
    )
    def test_jobseeker_cannot_access_admin_statistics(self, _interpret, _answer):
        self._login("rohit", "user-password")

        response = self._api("How many jobs are active?")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            json.loads(response.json()["answer"]),
            {"message": "That information is only available to Jobify administrators."},
        )
        self.assertEqual(response.json()["role"], "Jobseeker")

    def test_jobseeker_search_only_returns_available_database_jobs(self):
        jobs = search_jobs({"query": "Python"}, is_admin=False)

        self.assertEqual([job["title"] for job in jobs], ["Python Developer"])

    def test_jobseeker_application_data_is_limited_to_their_own_records(self):
        AppliedJob.objects.create(customer=self.jobseeker, job=self.python_job)
        other_job = self._job("Other Customer's Job", "Active")
        AppliedJob.objects.create(customer=self.other_customer, job=other_job)

        result = get_chatbot_data({"intent": "my_applications"}, self.jobseeker, False)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["job"]["title"], "Python Developer")
        self.assertNotIn("Other Customer's Job", str(result))
        self.assertNotIn("rohit@example.com", str(result))

    def test_admin_application_lookup_returns_only_job_aggregate(self):
        AppliedJob.objects.create(customer=self.jobseeker, job=self.python_job)
        AppliedJob.objects.create(customer=self.other_customer, job=self.python_job)

        result = get_chatbot_data(
            {"intent": "applications_for_job", "job_title": "Python Developer", "query": ""},
            self.admin,
            True,
        )

        self.assertEqual(result["application_count"], 2)
        self.assertNotIn("rohit@example.com", str(result))
        self.assertNotIn("other@example.com", str(result))

    def test_admin_top_jobs_uses_application_records(self):
        AppliedJob.objects.create(customer=self.jobseeker, job=self.python_job)
        AppliedJob.objects.create(customer=self.other_customer, job=self.python_job)
        AppliedJob.objects.create(customer=self.admin, job=self.closed_job)

        result = get_chatbot_data({"intent": "top_jobs"}, self.admin, True)

        self.assertEqual(result[0]["title"], "Python Developer")
        self.assertEqual(result[0]["application_count"], 2)

    def test_jobseeker_can_check_own_application_for_a_closed_job(self):
        AppliedJob.objects.create(customer=self.jobseeker, job=self.closed_job)

        result = user_applied_check(self.jobseeker, self.closed_job.job_title)

        self.assertTrue(result["job_found"])
        self.assertTrue(result["applied"])

    def test_existing_apply_action_creates_application_not_saved_job(self):
        self._login("rohit", "user-password")

        response = self.client.get(
            reverse("apply_job", args=[self.python_job.pk, self.jobseeker.username])
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AppliedJob.objects.filter(customer=self.jobseeker, job=self.python_job).exists()
        )
        self.assertFalse(
            SavedJob.objects.filter(customer=self.jobseeker, job=self.python_job).exists()
        )

    @patch("jobify_app.chatbot_views.generate_answer", return_value="verified response")
    @patch(
        "jobify_app.chatbot_views.interpret_question",
        return_value={
            "intent": "admin_stats", "query": "", "title": "", "company": "",
            "location": "", "skills": "", "employment_type": "", "job_title": "",
        },
    )
    def test_chatbot_api_requires_csrf_token(self, _interpret, _answer):
        client = Client(enforce_csrf_checks=True)
        session = client.session
        session["customer_id"] = self.admin.pk
        session.save()
        client.get(reverse("admin_home"))

        missing_token = client.post(
            reverse("chatbot_api"),
            data=json.dumps({"message": "Job totals"}),
            content_type="application/json",
        )
        self.assertEqual(missing_token.status_code, 403)

        csrf_token = client.cookies["csrftoken"].value
        valid_token = client.post(
            reverse("chatbot_api"),
            data=json.dumps({"message": "Job totals"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(valid_token.status_code, 200)

    @patch("jobify_app.chatbot_views.generate_answer", side_effect=OllamaUnavailable)
    @patch("jobify_app.chatbot_views.interpret_question", side_effect=OllamaUnavailable)
    def test_offline_model_returns_verified_admin_fallback(self, _interpret, _answer):
        self._login("admin", "admin-password")

        response = self._api("How many active jobs?")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["model_available"])
        self.assertIn("2 total jobs: 1 active and 1 closed", response.json()["answer"])
