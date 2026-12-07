
import logging
from decimal import Decimal

import razorpay
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Booking, Payment

logger = logging.getLogger(__name__)


def get_razorpay_client():
    key_id = settings.RAZORPAY_KEY_ID
    key_secret = settings.RAZORPAY_KEY_SECRET

    if not key_id or not key_secret:
        raise ValueError(
            "Razorpay API Key ID or Key Secret is missing from Django settings."
        )

    if not key_id.startswith("rzp_test_") and not key_id.startswith("rzp_live_"):
        raise ValueError("Razorpay API Key ID has an invalid format.")

    return razorpay.Client(auth=(key_id, key_secret))


@login_required
def initiate_payment(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("room", "room__hotel"),
        id=booking_id,
        guest=request.user
    )

    if booking.status != "pending":
        messages.error(request, "This booking is not awaiting payment.")
        return redirect("booking_history")

    if booking.total_amount <= Decimal("0.00"):
        messages.error(request, "Invalid booking amount.")
        return redirect("booking_history")

    try:
        client = get_razorpay_client()

        amount_paise = int(booking.total_amount * 100)

        order = client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "receipt": str(booking.booking_reference),
            "notes": {
                "booking_id": str(booking.id),
                "hotel": booking.room.hotel.name,
            }
        })

        payment, created = Payment.objects.get_or_create(
            booking=booking,
            defaults={
                "amount": booking.total_amount,
                "payment_method": "razorpay",
                "status": "pending",
            }
        )

        if not created and payment.status == "successful":
            messages.info(request, "This booking has already been paid.")
            return redirect("booking_success", booking_id=booking.id)

        payment.amount = booking.total_amount
        payment.payment_method = "razorpay"
        payment.razorpay_order_id = order["id"]
        payment.transaction_id = ""
        payment.status = "pending"
        payment.paid_at = None
        payment.save()

        return render(request, "bookings/payment_checkout.html", {
            "booking": booking,
            "razorpay_key_id": settings.RAZORPAY_KEY_ID,
            "razorpay_order_id": order["id"],
            "amount_paise": amount_paise,
            "user_email": request.user.email,
        })

    except Exception:
        logger.exception("StayEase payment initiation failed")
        messages.error(
            request,
            "Unable to start payment. Check the server terminal."
        )
        return redirect("booking_history")


@login_required
@require_POST
def verify_payment(request, booking_id):
    booking = get_object_or_404(
        Booking,
        id=booking_id,
        guest=request.user
    )

    payment = get_object_or_404(
        Payment,
        booking=booking,
        payment_method="razorpay"
    )

    if payment.status == "successful":
        return redirect("booking_success", booking_id=booking.id)

    razorpay_payment_id = request.POST.get("razorpay_payment_id", "")
    razorpay_order_id = request.POST.get("razorpay_order_id", "")
    razorpay_signature = request.POST.get("razorpay_signature", "")

    if (
        not razorpay_payment_id
        or not razorpay_order_id
        or not razorpay_signature
        or razorpay_order_id != payment.razorpay_order_id
    ):
        messages.error(request, "Invalid payment response.")
        return redirect("booking_history")

    try:
        client = get_razorpay_client()

        client.utility.verify_payment_signature({
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": razorpay_payment_id,
            "razorpay_signature": razorpay_signature,
        })

        razorpay_payment = client.payment.fetch(razorpay_payment_id)

        if razorpay_payment.get("order_id") != payment.razorpay_order_id:
            raise ValueError("Payment order does not match.")

        expected_amount = int(payment.amount * 100)

        if int(razorpay_payment.get("amount", 0)) != expected_amount:
            raise ValueError("Payment amount does not match.")

        if razorpay_payment.get("status") == "authorized":
            client.payment.capture(razorpay_payment_id, expected_amount)
            razorpay_payment = client.payment.fetch(razorpay_payment_id)

        if razorpay_payment.get("status") != "captured":
            raise ValueError("Payment has not been captured.")

        with transaction.atomic():
            locked_booking = Booking.objects.select_for_update().get(
                id=booking.id,
                guest=request.user
            )
            locked_payment = Payment.objects.select_for_update().get(
                id=payment.id,
                booking=locked_booking
            )

            if locked_payment.status != "successful":
                locked_payment.status = "successful"
                locked_payment.transaction_id = razorpay_payment_id
                locked_payment.paid_at = timezone.now()
                locked_payment.save()

                locked_booking.status = "confirmed"
                locked_booking.save(update_fields=["status"])

        messages.success(request, "Payment completed successfully.")
        return redirect("booking_success", booking_id=booking.id)

    except Exception:
        logger.exception(
            "Razorpay payment verification failed for booking ID %s",
            booking.id
        )
        messages.error(
            request,
            "Payment verification failed. Your booking has not been confirmed."
        )
        return redirect("booking_history")
