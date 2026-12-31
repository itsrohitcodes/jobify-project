from django.contrib.auth.hashers import identify_hasher, make_password
from django.db import migrations


def hash_customer_passwords(apps, schema_editor):
    Customer = apps.get_model("jobify_app", "Customer")
    for customer in Customer.objects.using(schema_editor.connection.alias).iterator():
        try:
            identify_hasher(customer.password)
        except ValueError:
            customer.password = make_password(customer.password)
            customer.save(update_fields=["password"])


class Migration(migrations.Migration):

    dependencies = [
        ("jobify_app", "0004_appliedjob"),
    ]

    operations = [
        migrations.RunPython(hash_customer_passwords),
    ]
