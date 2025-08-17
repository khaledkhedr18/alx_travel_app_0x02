from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from .models import Payment

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_payment_link_email(self, payment_id):
    payment = Payment.objects.get(pk=payment_id)
    context = {
        "booking": payment.booking,
        "checkout_url": payment.checkout_url,
        "payment": payment,
    }
    body = render_to_string("emails/payment_link.html", context)
    msg = EmailMessage(
        subject=f"Complete your booking payment #{payment.booking_id}",
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[payment.booking.user.email],
    )
    msg.content_subtype = "html"
    msg.send()

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_payment_success_email(self, payment_id):
    payment = Payment.objects.get(pk=payment_id)
    context = {"payment": payment}
    body = render_to_string("emails/payment_success.html", context)
    msg = EmailMessage(
        subject=f"Payment confirmed for Booking #{payment.booking_id}",
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[payment.booking.user.email],
    )
    msg.content_subtype = "html"
    msg.send()