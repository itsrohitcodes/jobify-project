from django.urls import path
from . import views
from . import chatbot_views

urlpatterns = [
    path("", views.index, name="index"),
    path("open_signup/", views.open_signup, name="open_signup"),
    path("signup/", views.signup, name="signup"),
    path("open_signin/", views.open_signin, name="open_signin"),
    path("signin/", views.signin, name="signin"),
    path("signout/", views.signout, name="signout"),
    path("admin_home/", views.admin_home, name="admin_home"),
    path("open_add_job/", views.open_add_job, name="open_add_job"),
    path("add_job/", views.add_job, name="add_job"),
    path("show_job/", views.show_job, name="show_job"),
    path("open_update_job/<int:job_id>/", views.open_update_job, name="open_update_job"),
    path("update_job/<int:job_id>/", views.update_job, name="update_job"),
    path("delete_job/<int:job_id>/", views.delete_job, name="delete_job"),
    path("view_job/<int:job_id>/", views.view_job, name="view_job"),
    path("job_details/<int:job_id>/<str:username>/", views.job_details, name="job_details"),
    path('saved_jobs/<str:username>/', views.saved_jobs, name='saved_jobs'),
    path("save_job/<int:job_id>/<str:username>/", views.save_job, name="save_job"),
    path('remove_saved_job/<int:saved_id>/<str:username>/', views.remove_saved_job, name="remove_saved_job"),
    path('apply_job/<int:job_id>/<str:username>/', views.apply_job, name="apply_job"),
    path('application_history/<str:username>/', views.application_history, name="application_history"),
    path('jobseeker_home/<str:username>/', views.jobseeker_home, name='jobseeker_home'),
    path("api/chatbot/", chatbot_views.chatbot_api, name="chatbot_api"),

]

