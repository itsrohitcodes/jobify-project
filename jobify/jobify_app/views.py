from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse
from django.contrib.auth.hashers import check_password, make_password
from .models import Customer, JobNotification
from .models import SavedJob, AppliedJob
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from urllib.request import urlopen, Request
from urllib.error import URLError
import json


ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def get_text(self):
        return unescape(" ".join(" ".join(self.parts).split()))


def fetch_arbeitnow_jobs(limit=100):
    request = Request(
        ARBEITNOW_API_URL,
        headers={"Accept": "application/json", "User-Agent": "Jobify/1.0"},
    )

    try:
        with urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, json.JSONDecodeError, OSError):
        return [], "Unable to load live jobs from Arbeitnow right now."

    return [normalize_arbeitnow_job(item) for item in payload.get("data", [])[:limit]], ""


def normalize_arbeitnow_job(item):
    parser = _TextExtractor()
    parser.feed(item.get("description", "") or "")

    tags = item.get("tags") or []
    job_types = item.get("job_types") or []
    job_type = " ".join(job_types).lower()

    if "intern" in job_type:
        employment_type = "Internship"
    elif "part" in job_type:
        employment_type = "Part-Time"
    else:
        employment_type = "Full-Time"

    location = item.get("location") or "Remote"
    if item.get("remote") and "remote" not in location.lower():
        location = f"{location} (Remote)"

    created_at = item.get("created_at")
    if isinstance(created_at, (int, float)):
        posted_date = datetime.fromtimestamp(created_at).strftime("%Y-%m-%d")
    else:
        posted_date = str(created_at or "")

    return {
        "slug": item.get("slug", ""),
        "job_title": item.get("title") or "Untitled Job",
        "company_name": item.get("company_name") or "Unknown Company",
        "job_description": parser.get_text() or "No description provided.",
        "job_role": job_types[0] if job_types else "Professional",
        "required_skills": ", ".join(tags) if tags else "Not specified",
        "experience_required": "Not specified",
        "job_location": location,
        "employment_type": employment_type,
        "salary_package": "Not disclosed",
        "number_of_openings": 1,
        "application_deadline": None,
        "apply_link": item.get("url") or "",
        "posted_date": posted_date,
        "job_status": "Active",
        "company_logo": "",
        "source": "Arbeitnow",
    }

# Home Page
def index(request):
    return render(request, "jobify_app/index.html")


# Open Sign Up Page
def open_signup(request):
    return render(request, "jobify_app/signup.html")


# Save Sign Up Data
def signup(request):
    if request.method == "POST":
        username = request.POST.get('username')
        password = request.POST.get('password')
        email = request.POST.get('email')
        mobile = request.POST.get('mobile')
        address = request.POST.get('address')

        try:
            Customer.objects.get(username = username)
            return HttpResponse("Duplicate username!")
        
        except:
            Customer.objects.create(
                username=username,
                password=make_password(password),
                email=email,
                mobile=mobile,
                address=address
            )

    return render(request, "jobify_app/signin.html")


# Open Sign In Page
def open_signin(request):
    return render(request, "jobify_app/signin.html")


# Verify Sign In Page
def signin(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        try:
            customer = Customer.objects.get(username=username)
            if not check_password(password, customer.password):
                raise Customer.DoesNotExist
            request.session.cycle_key()
            request.session["customer_id"] = customer.pk

            if customer.username.casefold() == "admin":
                return redirect("admin_home")
            else:
                return redirect('jobseeker_home', username=customer.username)
            
        except Customer.DoesNotExist:
            return HttpResponse("Please signup before signin")

    return render(request, "jobify_app/signin.html")


# Sign Out Page
def signout(request):
    request.session.flush()
    return redirect('open_signin')


# Open Admin Home Page
def admin_home(request):
    return render(request, "jobify_app/admin_home.html")


# Open Add Job Page
def open_add_job(request):
    return render(request, "jobify_app/add_job.html")


# Save Add Job Data
def add_job(request):
    if request.method == 'POST':
        job_title = request.POST.get('job_title', '').strip() or request.POST.get('name', '').strip()
        company_name = request.POST.get('company_name', '').strip() or request.POST.get('name', '').strip()
        job_description = request.POST.get('job_description', '').strip() or 'Exciting opportunity to work with our team.'
        job_role = request.POST.get('job_role', '').strip() or request.POST.get('cuisine', '').strip() or 'Developer'
        required_skills = request.POST.get('required_skills', '').strip() or 'Problem Solving, Communication'
        experience_required = request.POST.get('experience_required', '').strip() or '0-2 years'
        job_location = request.POST.get('job_location', '').strip() or 'Remote / Bangalore'
        employment_type = request.POST.get('employment_type', 'Full-Time').strip()
        salary_package = request.POST.get('salary_package', '').strip() or 'Competitive'
        number_of_openings = request.POST.get('number_of_openings', '1').strip()
        application_deadline_str = request.POST.get('application_deadline', '').strip()
        apply_link = request.POST.get('apply_link', '').strip() or '#'
        
        try:
            JobNotification.objects.get(company_name=company_name)
            return HttpResponse("Duplicate company name!")
        except JobNotification.DoesNotExist:
            
            application_deadline = None
            JobNotification.objects.create(
            job_title=job_title,
            company_name=company_name,
            job_description=job_description,
            job_role=job_role,
            required_skills=required_skills,
            experience_required=experience_required,
            job_location=job_location,
            employment_type=employment_type,
            salary_package=salary_package,
            number_of_openings=number_of_openings,
            application_deadline=application_deadline,
            apply_link=apply_link
        )
        return HttpResponse("Job notification added Successfully!")


# Show All Listed Job Page
def show_job(request):
    jobs = JobNotification.objects.all().order_by('-posted_date')

    return render(request, 'jobify_app/show_job.html', {'jobs': jobs})


# Open Update Job Page
def open_update_job(request, job_id):
    try:
        job = JobNotification.objects.get(id=job_id)
        return render(request, 'jobify_app/update_job.html', {'job': job})
    except JobNotification.DoesNotExist:
        return HttpResponse("Job not found.")



# Save Updated Job Data
def update_job(request, job_id):
    """Update an existing Job Notification."""

    job = get_object_or_404(JobNotification, id=job_id)

    if request.method == 'POST':

        job.job_title = request.POST.get('job_title', job.job_title).strip()
        job.company_name = request.POST.get('company_name', job.company_name).strip()
        job.job_description = request.POST.get('job_description', job.job_description).strip()
        job.job_role = request.POST.get('job_role', job.job_role).strip()
        job.required_skills = request.POST.get('required_skills', job.required_skills).strip()
        job.experience_required = request.POST.get('experience_required', job.experience_required).strip()
        job.job_location = request.POST.get('job_location', job.job_location).strip()
        job.employment_type = request.POST.get('employment_type', job.employment_type).strip()
        job.salary_package = request.POST.get('salary_package', job.salary_package).strip()

        # Number of openings
        openings_str = request.POST.get('number_of_openings', '').strip()

        if openings_str:
            try:
                job.number_of_openings = max(1, int(openings_str))
            except ValueError:
                pass

        # Application deadline
        deadline_str = request.POST.get('application_deadline', '').strip()

        if deadline_str:
            try:
                job.application_deadline = datetime.strptime(
                    deadline_str, '%Y-%m-%d'
                ).date()
            except ValueError:
                pass

        # Apply link
        job.apply_link = request.POST.get(
            'apply_link', job.apply_link
        ).strip()

        # Job status
        job.job_status = request.POST.get(
            'job_status', job.job_status
        ).strip()

        # Company logo
        logo_str = request.POST.get(
            'company_logo', ''
        ).strip() or request.POST.get('picture', '').strip()

        if logo_str:
            job.company_logo = logo_str

        job.save()

        return redirect('show_job')

    return render(request, 'jobify_app/update_job.html', {'job': job})


# Delete Saved Job Data
def delete_job(request, job_id):
    try:
        job = JobNotification.objects.get(id=job_id)
        job.delete()
        return redirect('show_job')
    except JobNotification.DoesNotExist:
        return HttpResponse("Job not found.")


# View Job Details
def view_job(request, job_id):
    job = get_object_or_404(JobNotification, id=job_id)

    applications = []

    return render(request, 'jobify_app/view_job.html', {
        'job': job,
        'applications': applications
    })


# View Job Details
def job_details(request, job_id, username):

    job = get_object_or_404(JobNotification, id=job_id)

    return render(request, 'jobify_app/view_details.html', {
        'job': job,
        'username': username
    })


# Save Job
def save_job(request, job_id, username):
    customer = get_object_or_404(
        Customer,
        username=username
    )

    job = get_object_or_404(
        JobNotification,
        id=job_id
    )

    SavedJob.objects.get_or_create(
        customer=customer,
        job=job
    )

    return redirect('saved_jobs', username=username)


# Saved Job
def saved_jobs(request, username):
    customer = get_object_or_404(Customer, username=username)
    saved_entries = customer.saved_jobs.all()
    return render(request, 'jobify_app/saved_jobs.html',
                  {'saved_entries': saved_entries, 'username': username})


# Remove Saved Job
def remove_saved_job(request, saved_id, username):
    saved_job = get_object_or_404(SavedJob, id=saved_id)
    saved_job.delete()

    return redirect('saved_jobs', username=username)


# Apply for Job
def apply_job(request, job_id, username):
    customer = get_object_or_404(Customer, username=username)
    job = get_object_or_404(JobNotification, id=job_id)

    # Check if the job has already been applied for
    if AppliedJob.objects.filter(customer=customer, job=job).exists():
        return HttpResponse("You have already applied for this job.")

    # Create a new application entry
    AppliedJob.objects.create(customer=customer, job=job)

    return redirect('jobseeker_home', username=username)


# Application History Page
def application_history(request, username):
    customer = get_object_or_404(Customer, username=username)

    applied_jobs = customer.applied_jobs.select_related("job").all()

    return render(request, 'jobify_app/applications.html', {
        'applied_jobs': applied_jobs,
        'username': username
    })


# Jobseeker Home Page
def jobseeker_home(request, username):
    jobs = JobNotification.objects.all().order_by('-posted_date')
    live_jobs, live_jobs_error = fetch_arbeitnow_jobs()

    query = request.GET.get('q', '').strip().lower()
    location = request.GET.get('location', '').strip().lower()
    skills = request.GET.get('skills', '').strip().lower()
    experience = request.GET.get('experience', '').strip().lower()
    employment_type = request.GET.get('employment_type', '').strip()

    if query:
        jobs = jobs.filter(
            job_title__icontains=query
        ) | jobs.filter(company_name__icontains=query)
        live_jobs = [
            job for job in live_jobs
            if query in job["job_title"].lower()
            or query in job["company_name"].lower()
        ]

    if location:
        jobs = jobs.filter(job_location__icontains=location)
        live_jobs = [
            job for job in live_jobs
            if location in job["job_location"].lower()
        ]

    if skills:
        jobs = jobs.filter(required_skills__icontains=skills)
        live_jobs = [
            job for job in live_jobs
            if skills in job["required_skills"].lower()
        ]

    if experience:
        jobs = jobs.filter(experience_required__icontains=experience)
        live_jobs = [
            job for job in live_jobs
            if experience in job["experience_required"].lower()
        ]

    if employment_type:
        jobs = jobs.filter(employment_type=employment_type)
        live_jobs = [
            job for job in live_jobs
            if job["employment_type"] == employment_type
        ]

    saved_job_ids = set(
        SavedJob.objects.filter(customer__username=username).values_list('job_id', flat=True)
    )
    applied_job_ids = set(
        AppliedJob.objects.filter(customer__username=username).values_list('job_id', flat=True)
    )

    return render(request, 'jobify_app/jobseeker_home.html', {
        'job': jobs,
        'live_jobs': live_jobs,
        'live_jobs_error': live_jobs_error,
        'username': username,
        'saved_job_ids': saved_job_ids,
        'applied_job_ids': applied_job_ids,
    })


