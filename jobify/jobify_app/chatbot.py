from django.db.models import Count, Q
from django.utils import timezone

from .models import AppliedJob, JobNotification, SavedJob


MAX_JOBS = 6


def _job_data(job, application_count=None):
    result = {
        "id": job.pk,
        "title": job.job_title,
        "company": job.company_name,
        "description": job.job_description[:1200],
        "role": job.job_role,
        "skills": job.required_skills,
        "experience": job.experience_required,
        "location": job.job_location,
        "employment_type": job.employment_type,
        "salary": job.salary_package,
        "deadline": job.application_deadline.isoformat() if job.application_deadline else None,
        "posted": timezone.localtime(job.posted_date).strftime("%Y-%m-%d"),
        "status": job.job_status,
    }
    if application_count is not None:
        result["application_count"] = application_count
    return result


def admin_statistics():
    return {
        "total_jobs": JobNotification.objects.count(),
        "active_jobs": JobNotification.objects.filter(job_status="Active").count(),
        "closed_jobs": JobNotification.objects.filter(job_status="Closed").count(),
        "total_applications": AppliedJob.objects.count(),
    }


def _base_jobs(is_admin):
    jobs = JobNotification.objects.all()
    if not is_admin:
        jobs = jobs.filter(job_status="Active").filter(
            Q(application_deadline__isnull=True)
            | Q(application_deadline__gte=timezone.localdate())
        )
    return jobs


def search_jobs(filters, is_admin=False):
    jobs = _base_jobs(is_admin)
    for field, lookup in (
        ("title", "job_title"),
        ("company", "company_name"),
        ("location", "job_location"),
        ("skills", "required_skills"),
        ("employment_type", "employment_type"),
    ):
        value = filters.get(field, "")
        if value:
            jobs = jobs.filter(**{lookup + "__icontains": value})

    query = filters.get("query", "")
    if query:
        jobs = jobs.filter(
            Q(job_title__icontains=query)
            | Q(company_name__icontains=query)
            | Q(job_role__icontains=query)
            | Q(required_skills__icontains=query)
            | Q(job_location__icontains=query)
        )
    return [_job_data(job) for job in jobs.order_by("-posted_date")[:MAX_JOBS]]


def _find_job(job_title, is_admin):
    if not job_title:
        return None
    jobs = _base_jobs(is_admin)
    return (
        jobs.filter(job_title__iexact=job_title).first()
        or jobs.filter(job_title__icontains=job_title).order_by("-posted_date").first()
        or jobs.filter(company_name__icontains=job_title).order_by("-posted_date").first()
    )


def job_details(job_title, is_admin=False):
    job = _find_job(job_title, is_admin)
    return _job_data(job) if job else None


def recent_jobs(is_admin=False):
    jobs = _base_jobs(is_admin).order_by("-posted_date")[:MAX_JOBS]
    return [_job_data(job) for job in jobs]


def top_jobs():
    jobs = (
        JobNotification.objects.annotate(application_count=Count("appliedjob"))
        .order_by("-application_count", "-posted_date")[:MAX_JOBS]
    )
    return [_job_data(job, job.application_count) for job in jobs]


def applications_for_job(job_title):
    job = _find_job(job_title, is_admin=True)
    if not job:
        return None
    return {
        "job": _job_data(job),
        "application_count": AppliedJob.objects.filter(job=job).count(),
    }


def user_applications(customer):
    applications = (
        AppliedJob.objects.filter(customer=customer)
        .select_related("job")
        .order_by("-applied_at")[:MAX_JOBS]
    )
    return [
        {
            "job": _job_data(application.job),
            "applied_at": timezone.localtime(application.applied_at).strftime("%Y-%m-%d %H:%M"),
            "status": "Recorded",
        }
        for application in applications
    ]


def user_saved_jobs(customer):
    entries = (
        SavedJob.objects.filter(customer=customer)
        .select_related("job")
        .order_by("-saved_at")[:MAX_JOBS]
    )
    return [_job_data(entry.job) for entry in entries]


def user_applied_check(customer, job_title):
    job = _find_job(job_title, is_admin=True)
    if not job:
        return {"job_found": False, "applied": False}
    return {
        "job_found": True,
        "job": _job_data(job),
        "applied": AppliedJob.objects.filter(customer=customer, job=job).exists(),
    }


def get_chatbot_data(parsed, customer, is_admin):
    intent = parsed["intent"]
    if intent == "admin_stats" and is_admin:
        return admin_statistics()
    if intent == "applications_for_job" and is_admin:
        return applications_for_job(parsed["job_title"] or parsed["query"])
    if intent == "recent_jobs":
        return recent_jobs(is_admin)
    if intent == "top_jobs" and is_admin:
        return top_jobs()
    if intent == "search_jobs":
        return search_jobs(parsed, is_admin)
    if intent == "job_details":
        return job_details(parsed["job_title"] or parsed["query"], is_admin)
    if intent == "my_applications" and not is_admin:
        return user_applications(customer)
    if intent == "saved_jobs" and not is_admin:
        return user_saved_jobs(customer)
    if intent == "applied_check" and not is_admin:
        return user_applied_check(customer, parsed["job_title"] or parsed["query"])
    if intent in {"apply_help", "employment_types", "career_general"}:
        return {}
    if intent == "admin_stats" and not is_admin:
        return {"message": "That information is only available to Jobify administrators."}
    if intent in {"applications_for_job", "top_jobs"} and not is_admin:
        return {"message": "That information is only available to Jobify administrators."}
    if intent in {"my_applications", "saved_jobs", "applied_check"} and is_admin:
        return {"message": "Personal jobseeker records are unavailable in the Admin chat."}
    return {"message": "I can help with Jobify jobs, applications, or career questions."}


def offline_answer(intent, database_result, is_admin):
    prefix = "The local AI model is unavailable; here is verified Jobify information. "
    if intent == "admin_stats" and is_admin:
        return (
            prefix
            + "There are {total_jobs} total jobs: {active_jobs} active and "
            "{closed_jobs} closed, with {total_applications} recorded applications."
        ).format(**database_result)
    if intent == "applications_for_job" and is_admin and database_result:
        return (
            prefix
            + "{job[title]} at {job[company]} has {application_count} recorded applications."
        ).format(**database_result)
    if intent == "applications_for_job" and is_admin:
        return prefix + "I couldn't find that job in Jobify's listings."
    if intent == "top_jobs" and is_admin:
        if database_result:
            job = database_result[0]
            if not job["application_count"]:
                return prefix + "No applications have been recorded yet."
            return prefix + "{title} has the most applications ({application_count}).".format(**job)
        return prefix + "No job records are available."
    if intent in {"recent_jobs", "search_jobs"}:
        if database_result:
            listings = "; ".join(
                "{title} at {company} ({location})".format(**job)
                for job in database_result
            )
            return prefix + "Matching jobs: " + listings
        return prefix + "No matching jobs were found."
    if intent == "job_details":
        if database_result:
            return (
                prefix
                + "{title} at {company}: {location}; {employment_type}; salary "
                "{salary}; experience {experience}; skills {skills}; deadline {deadline}."
            ).format(**database_result)
        return prefix + "I couldn't find that job in the listings available to you."
    if intent == "my_applications" and not is_admin:
        if database_result:
            return prefix + "Your recorded applications: " + "; ".join(
                "{job[title]} at {job[company]} ({status}, {applied_at})".format(**item)
                for item in database_result
            )
        return prefix + "You have no recorded applications."
    if intent == "saved_jobs" and not is_admin:
        if database_result:
            return prefix + "Your saved jobs: " + "; ".join(
                "{title} at {company}".format(**job) for job in database_result
            )
        return prefix + "You have no saved jobs."
    if intent == "applied_check" and not is_admin:
        if not database_result.get("job_found"):
            return prefix + "I couldn't identify an active job by that title; please specify its title."
        state = "have" if database_result["applied"] else "have not"
        return prefix + "You {0} applied for {1}.".format(
            state, database_result["job"]["title"]
        )
    if intent == "apply_help":
        return "Open a job's details and use Jobify's existing Apply Now action to submit an application."
    if intent == "employment_types":
        return (
            "Full-time roles are ongoing positions with regular working hours; part-time "
            "roles have fewer hours; internships are usually temporary learning-focused roles."
        )
    return "The local AI model is unavailable right now. Please start Ollama and try again."
