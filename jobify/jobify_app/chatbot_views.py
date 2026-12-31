import json
import re

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .chatbot import get_chatbot_data, offline_answer
from .models import Customer, JobNotification
from .slm import OllamaUnavailable, generate_answer, interpret_question


MAX_MESSAGE_LENGTH = 1000


@require_POST
def chatbot_api(request):
    customer_id = request.session.get("customer_id")
    if not customer_id:
        return JsonResponse({"error": "Please sign in to use Jobify Chat."}, status=401)

    try:
        customer = Customer.objects.get(pk=customer_id)
    except Customer.DoesNotExist:
        request.session.flush()
        return JsonResponse({"error": "Your session has expired. Please sign in again."}, status=401)

    if request.content_type != "application/json":
        return JsonResponse({"error": "Send a JSON request."}, status=415)
    if len(request.body) > 10000:
        return JsonResponse({"error": "The request is too large."}, status=413)
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "The request body must be valid JSON."}, status=400)
    if not isinstance(body, dict):
        return JsonResponse({"error": "The request body must be a JSON object."}, status=400)

    question = body.get("message")
    if not isinstance(question, str) or not question.strip():
        return JsonResponse({"error": "Enter a message before sending."}, status=400)
    question = question.strip()
    if len(question) > MAX_MESSAGE_LENGTH:
        return JsonResponse({"error": "Messages must be 1000 characters or fewer."}, status=400)

    history = body.get("history", [])
    if not isinstance(history, list):
        history = []
    safe_history = [
        {"role": item["role"], "content": item["content"][:500]}
        for item in history[-4:]
        if isinstance(item, dict)
        and item.get("role") in {"user", "assistant"}
        and isinstance(item.get("content"), str)
    ]

    is_admin = customer.username.casefold() == "admin"
    role = "Admin" if is_admin else "Jobseeker"
    model_available = True
    try:
        parsed = interpret_question(question, safe_history)
    except OllamaUnavailable:
        parsed = _fallback_intent(question, is_admin, safe_history)
        model_available = False

    database_result = get_chatbot_data(parsed, customer, is_admin)
    try:
        answer = generate_answer(question, role, parsed["intent"], database_result)
    except OllamaUnavailable:
        model_available = False
        answer = offline_answer(parsed["intent"], database_result, is_admin)

    return JsonResponse(
        {
            "answer": answer,
            "role": role,
            "model_available": model_available,
        }
    )


def _fallback_intent(question, is_admin, history=None):
    text = question.casefold()
    conversation = " ".join(
        [question]
        + [
            item["content"]
            for item in (history or [])
            if item.get("role") in {"user", "assistant"}
        ]
    )
    conversation_folded = conversation.casefold()
    intent = "general"
    job_title = next(
        (
            job.job_title
            for job in JobNotification.objects.all()
            if job.job_title.casefold() in conversation_folded
        ),
        "",
    )
    if is_admin and "application" in text and job_title:
        intent = "applications_for_job"
    elif any(term in text for term in ("how many", "statistics", "summary", "total jobs", "active jobs")):
        intent = "admin_stats" if is_admin else "search_jobs"
    elif any(term in text for term in ("most applications", "most applied", "top jobs")):
        intent = "top_jobs" if is_admin else "search_jobs"
    elif any(term in text for term in ("recent", "recently posted", "latest jobs")):
        intent = "recent_jobs"
    elif any(term in text for term in ("my application", "application history")):
        intent = "my_applications"
    elif "saved job" in text:
        intent = "saved_jobs"
    elif "applied" in text and not is_admin:
        intent = "applied_check"
    elif any(term in text for term in ("how to apply", "how can i apply", "how do i apply", "apply for")):
        intent = "apply_help"
    elif any(term in text for term in ("internship", "part-time", "full-time")):
        intent = "employment_types"
    elif any(term in text for term in ("job", "jobs", "developer", "engineer", "remote", "python")):
        intent = "search_jobs"

    query = ""
    if intent in {"search_jobs", "job_details", "applications_for_job", "applied_check"}:
        if job_title and intent != "search_jobs":
            query = job_title
        else:
            ignored = {
                "a", "an", "and", "are", "any", "applied", "applications", "application",
                "for", "find", "have", "i", "in", "is", "job", "jobs", "me", "of",
                "please", "show", "the", "there", "to", "what", "which", "with",
            }
            words = re.findall(r"[a-z0-9+#.-]+", text)
            query = " ".join(word for word in words if word not in ignored)[:120]
    return {
        "intent": intent,
        "query": query,
        "title": "",
        "company": "",
        "location": "",
        "skills": "",
        "employment_type": "",
        "job_title": job_title or query,
    }
