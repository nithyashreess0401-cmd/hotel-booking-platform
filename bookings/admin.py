from django.contrib import admin

from django.contrib import admin
from .models import Hotel, Room, Guest, Booking, Payment, Review


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "country", "contact_number", "is_active")
    search_fields = ("name", "city", "country")
    list_filter = ("is_active", "country", "city")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = (
        "room_number", "hotel", "room_type",
        "price_per_night", "capacity", "is_active"
    )
    search_fields = ("room_number", "hotel__name")
    list_filter = ("room_type", "is_active", "hotel")


@admin.register(Guest)
class GuestAdmin(admin.ModelAdmin):
    list_display = ("user", "phone_number")
    search_fields = ("user__username", "phone_number")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "booking_reference", "guest", "room",
        "check_in", "check_out", "total_amount", "status"
    )
    search_fields = ("booking_reference", "guest__username")
    list_filter = ("status", "check_in", "check_out")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "booking", "amount", "payment_method",
        "transaction_id", "status"
    )
    search_fields = ("transaction_id", "booking__booking_reference")
    list_filter = ("status", "payment_method")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("hotel", "guest", "rating", "created_at")
    search_fields = ("hotel__name", "guest__username")
    list_filter = ("rating", "created_at")
