# PROTOTYPE / DEV ONLY — idempotent bootstrap for the local OIDC test stack.
# Run via: python manage.py shell < /dev-oidc/bootstrap_plane.py
# Marks the instance as set up and creates a god-mode admin so the stack is
# usable immediately after `docker compose up` with zero manual steps.

from django.utils import timezone

from plane.db.models import Profile, User
from plane.license.models import Instance, InstanceAdmin

ADMIN_EMAIL = "admin@plane.local"
ADMIN_PASSWORD = "admin-local-dev"  # dev stack only

instance = Instance.objects.first()
if instance is None:
    instance = Instance.objects.create(
        instance_name="Plane OIDC Dev",
        instance_id="plane-oidc-dev",
        current_version="dev",
        last_checked_at=timezone.now(),
    )
if not instance.is_setup_done:
    instance.is_setup_done = True
    instance.save()
    print("Instance marked as set up")

user = User.objects.filter(email=ADMIN_EMAIL).first()
if user is None:
    user = User.objects.create_user(
        email=ADMIN_EMAIL,
        username="plane-admin",
        password=ADMIN_PASSWORD,
        is_email_verified=True,
    )
    Profile.objects.get_or_create(user=user)
    print(f"Created admin user {ADMIN_EMAIL} / {ADMIN_PASSWORD}")

InstanceAdmin.objects.get_or_create(instance=instance, user=user, defaults={"role": 20, "is_verified": True})
print("Bootstrap complete: god-mode login admin@plane.local / admin-local-dev")
